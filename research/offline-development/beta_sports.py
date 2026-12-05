"""Season-frozen monotone beta calibration of ATP match and NFL decisive probabilities."""
import json
import sys
from datetime import timedelta
from itertools import groupby
from pathlib import Path

import numpy as np
from scipy.optimize import minimize
from scipy.special import expit
from tennis import replay as atp
from nfl import replay_nfl as nfl
from nov27_sports import rugby
from replay import score_arrays
from nov27_sensitivity import blocks

HERE = Path(__file__).resolve().parent


def design(p):
    p = np.asarray(p)
    assert np.all((p>0)&(p<1))
    return np.column_stack([np.log(p),-np.log1p(-p),np.ones(len(p))])


def calibrate(history, p):
    x = design([r[1] for r in history])
    y = np.array([r[2] for r in history],dtype=float)
    prior = np.array([1.,1.,0.])
    def objective(b):
        z = x@b
        delta = b-prior
        return np.sum(np.logaddexp(0,z)-y*z)+5*(delta@delta), x.T@(expit(z)-y)+10*delta
    fit = minimize(objective,prior,jac=True,method="L-BFGS-B",bounds=[(0,5),(0,5),(-3,3)])
    if not fit.success:
        raise ArithmeticError(fit.message)
    return expit(design(p)@fit.x),fit.x.tolist()


def bins(p,y):
    out = []
    for b in range(10):
        mask = np.minimum((10*p).astype(int),9)==b
        n = int(mask.sum())
        if n:
            f = float(y[mask].mean())
            z = 1.959963984540054
            center = (f+z*z/(2*n))/(1+z*z/n)
            half = z*np.sqrt(f*(1-f)/n+z*z/(4*n*n))/(1+z*z/n)
            out.append(dict(bin=b,n=n,mean_p=p[mask].mean(),frequency=f,wilson95=[max(0,center-half),min(1,center+half)]))
    return out


def tennis(folder):
    previous,report = [],{}
    refs = json.loads((HERE/"tennis/results.json").read_text())["development"]
    for year,rows in atp.predict(atp.load(folder)[0],first_scored=2018).items():
        p = np.array([r[2][0] for r in rows])
        y = np.array([r[1] for r in rows])
        if year>=2021:
            train = [r for r in previous if r[0]+timedelta(days=42)<=rows[0][0]]
            q,coef = calibrate(train,p)
            models = np.stack([p,q,(p+q)/2],axis=1)
            names = ["global_elo","beta","half_beta"]
            sample = [(r[0],r[1],v) for r,v in zip(rows,models)]
            item = atp.metrics(sample,year,names,8)
            assert abs(item["models"][names[0]]["log_loss"]-refs[str(year)]["models"][names[0]]["log_loss"])<1e-12
            report[year] = dict(training=len(train),coef=coef,calibration={n:bins(v,y) for n,v in zip(names,models.T)},**item)
        previous.extend((r[0],v,r[1]) for r,v in zip(rows,p))
    return report


def team_report(train,home,tie,base,y,weeks,family,expected_loss):
    q,coef = calibrate(train,home)
    adjusted = np.column_stack([(1-tie)*q,tie,(1-tie)*(1-q)])
    models = np.stack([base,adjusted,(base+adjusted)/2],axis=1)
    names = ["home_elo","beta","half_beta"]
    metrics = score_arrays(models,y,weeks,names,family)
    assert abs(metrics[0]["loss"]-expected_loss)<1e-12
    return dict(training=len(train),coef=coef,metrics=metrics,
        home_win_bins={n:bins(models[:,j,0],y==0) for j,n in enumerate(names)},
        intervals_pct={n:blocks(models[:,[0,j]],y,weeks,family) for j,n in enumerate(names) if j})


def football(path):
    games,_ = nfl.load(path)
    groups = iter((yr,list(group)) for yr,group in groupby(games,key=lambda r:r[0]))
    prior,report = [],{}
    refs = json.loads((HERE/"nfl/results.json").read_text())["development"]
    def score(p,y,weeks,names,original_family):
        year,rows = next(groups)
        np.testing.assert_array_equal(y,[1-int(np.sign(r[5])) for r in rows])
        base = p[:,0]
        tie = base[:,1]
        home = base[:,0]/(1-tie)
        if year>=2017:
            train = [r for r in prior if r[0]+timedelta(days=2)<=rows[0][1]]
            report[year] = team_report(train,home,tie,base,y,weeks,8,refs[str(year)]["models"][0]["loss"])
        prior.extend((r[1],h,label==0) for r,h,label in zip(rows,home,y) if label!=1)
    nfl.run(games,first_scored=2012,scorer=score)
    return report


def rugby_league(path):
    periods = {}
    def record(day,home,away,y,p):
        periods.setdefault(day.year,[]).append((day,y,p))
    refs = rugby(path,observe=record)
    prior,report = [],{}
    for year,rows in periods.items():
        base = np.array([r[2] for r in rows])
        tie = base[:,1]
        home = base[:,0]/(1-tie)
        y = np.array([r[1] for r in rows])
        if prior:
            assert max(r[0] for r in prior)<rows[0][0]
            weeks = [r[0].isocalendar()[:2] for r in rows]
            report[year] = team_report(prior,home,tie,base,y,weeks,4,refs[year]["metrics"][0]["loss"])
        prior.extend((r[0],h,label==0) for r,h,label in zip(rows,home,y) if label!=1)
    return report


if __name__=="__main__":
    folder = Path(sys.argv[1])
    print(json.dumps(dict(atp=tennis(folder/"tennis"),nfl=football(folder/"nfl.csv"),nrl=rugby_league(folder/"nrl.csv")),indent=2))
