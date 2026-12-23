"""Previous-season joint recalibration of home, draw and away probabilities."""
import json
import sys
from datetime import timedelta
from itertools import groupby
from pathlib import Path
import numpy as np
from scipy.optimize import minimize
from scipy.special import logsumexp,softmax
from beta_sports import nfl,rugby,score_arrays,blocks

NAMES=["home_elo","intercept_only","clr","scaled_clr","half_scaled_clr"]
PAIRS=[(0,1),(0,2),(0,3),(0,4),(1,2),(2,3)]


def clr(p):
    log=np.log(p)
    return log-log.mean(axis=1,keepdims=True)


def estimate(old,y,new,mode):
    features=clr(old)
    center=features.mean(axis=0)
    scale=np.maximum(features.std(axis=0),.1) if mode=="scaled_clr" else np.ones(3)
    def design(p):
        extra=(clr(p)-center)/scale
        return np.column_stack([np.ones(len(p)),extra]) if mode!="intercept_only" else np.ones((len(p),1))
    x=design(old)
    labels=np.eye(3)[y]
    def objective(v):
        coef=v.reshape(x.shape[1],3)
        z=np.log(old)+x@coef
        cost=np.sum(logsumexp(z,axis=1)-np.sum(labels*z,axis=1))+12.5*v@v
        grad=x.T@(softmax(z,axis=1)-labels)+25*coef
        return cost,grad.ravel()
    opt=minimize(objective,np.zeros(x.shape[1]*3),method="L-BFGS-B",jac=True,
                 options={"ftol":1e-13,"gtol":1e-8})
    assert opt.success
    coef=opt.x.reshape(x.shape[1],3)
    return softmax(np.log(new)+design(new)@coef,axis=1),dict(center=center.tolist(),scale=scale.tolist(),coefficients=coef.tolist())


def score(history,rows,expected,family):
    old=np.array([r[2] for r in history])
    y_old=np.array([r[1] for r in history])
    base=np.array([r[2] for r in rows])
    y=np.array([r[1] for r in rows])
    weeks=[r[0].isocalendar()[:2] for r in rows]
    estimates=[base]
    fits={}
    for name in NAMES[1:4]:
        p,fits[name]=estimate(old,y_old,base,name)
        estimates.append(p)
    arr=np.stack([*estimates,(base+estimates[-1])/2],axis=1)
    metrics=score_arrays(arr,y,weeks,NAMES,family)
    assert abs(metrics[0]["loss"]-expected)<1e-12
    return dict(training=len(old),fits=fits,metrics=metrics,intervals={
        NAMES[j]+"_vs_"+NAMES[i]:blocks(arr[:,[i,j]],y,weeks,family) for i,j in PAIRS})


def run(folder):
    root=Path(__file__).parent
    games,_=nfl.load(folder/"nfl.csv")
    years=iter((k,list(g)) for k,g in groupby(games,key=lambda r:r[0]))
    periods={}
    def observe(p,y,weeks,names,family):
        yr,g=next(years)
        np.testing.assert_array_equal(y,[1-int(np.sign(r[-1])) for r in g])
        periods[yr]=[(r[1],v,b) for r,v,b in zip(g,y,p[:,0])]
    nfl.run(games,first_scored=2012,scorer=observe)
    rugby_periods={}
    def record(d,h,a,y,p):
        rugby_periods.setdefault(d.year,[]).append((d,y,p))
    rugby_ref=rugby(folder/"nrl.csv",observe=record)
    nfl_ref=json.loads((root/"nfl/results.json").read_text())["development"]
    out={}
    for sport,groups,start,delay in [("nfl",periods,2017,2),("nrl",rugby_periods,2025,1)]:
        out[sport]={}
        past=[]
        for year,rows in groups.items():
            if year>=start:
                eligible=[r for r in past if r[0]+timedelta(days=delay)<=rows[0][0]]
                expected=nfl_ref[str(year)]["models"][0]["loss"] if sport=="nfl" else rugby_ref[year]["metrics"][0]["loss"]
                out[sport][year]=score(eligible,rows,expected,36)
            past.extend(rows)
    return out


if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2,allow_nan=False))
