"""Discretize standardized latent margin laws and fit them to earlier observed integer margins."""
import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
from scipy.optimize import minimize
from scipy.special import gamma,gammaincc,ndtr,owens_t
from head_to_head import baseline_seasons
from margin_law import paired
from opponent_strength import blocks,score_arrays
from paired_hac import holm

SHAPES = ["normal","power_1.4","power_3.5","skew_-3","skew_3"]
NAMES = ["source_recent_form",*SHAPES,"frozen_power_choice","frozen_skew_choice","half_best"]
PAIRS = [(0,j) for j in range(1,len(NAMES))]+[(1,6),(1,7)]


def cdf(z,shape):
    if shape=="normal":
        return ndtr(z)
    name,value = shape.split("_")
    a = float(value)
    if name=="power":
        scale = np.sqrt(gamma(1/a)/gamma(3/a))
        tail = .5*gammaincc(1/a,(abs(z)/scale)**a)
        return np.where(z<0,tail,1-tail)
    mean = a/np.sqrt(1+a*a)*np.sqrt(2/np.pi)
    q = z*np.sqrt(1-mean*mean)+mean
    return ndtr(q)-2*owens_t(q,a)


def interval(lo,hi,shape):
    # Reflect positive-tail intervals to avoid cancellation near one.
    reflected = {"skew_-3":"skew_3","skew_3":"skew_-3"}.get(shape,shape)
    return np.where(lo>0,cdf(-lo,reflected)-cdf(-hi,reflected),cdf(hi,shape)-cdf(lo,shape))


def fit(mu,scale,margin,shape,interval_fn=interval):
    def objective(v):
        center = mu+v[0]
        dispersion = scale*np.exp(v[1])
        mass = interval_fn((margin-.5-center)/dispersion,(margin+.5-center)/dispersion,shape)
        return -np.log(np.maximum(mass,1e-14)).sum()+12.5*(v@v)
    opt = minimize(objective,np.zeros(2),method="Powell",options={"xtol":1e-7,"ftol":1e-10},bounds=[(-1.,1.),(-.7,.7)])
    if not opt.success:
        raise ArithmeticError(opt.message)
    return opt.x,opt.fun


def run(folder, shapes=SHAPES, names=NAMES, probability=cdf, interval_fn=interval, reflection=None):
    if reflection is None:
        reflection = {"skew_-3":"skew_3","skew_3":"skew_-3"}
    history,report = [],{}
    for season,games,rows,digest,receipt in baseline_seasons(folder):
        rates = np.array([r["rates"] for r in rows])
        mu,scale = rates[:,0]-rates[:,1],np.sqrt(rates.sum(axis=1))
        base = np.array([r["p"] for r in rows])
        laws,coefs,objectives = [],[],[]
        for shape in shapes:
            if history:
                v,cost = fit(*map(np.concatenate,zip(*history)),shape,interval_fn)
            else:
                v,cost = np.zeros(2),0.
            center,dispersion = mu+v[0],scale*np.exp(v[1])
            low,high = (-.5-center)/dispersion,(.5-center)/dispersion
            reflect = reflection.get(shape,shape)
            laws.append(np.column_stack([probability(-high,reflect),interval_fn(low,high,shape),probability(low,shape)]))
            coefs.append(v.tolist())
            objectives.append(cost)
        power = int(np.argmin(objectives[:3]))
        skew = [0,3,4][np.argmin(np.array(objectives)[[0,3,4]])]
        best = int(np.argmin(objectives))
        p = np.stack([base,*laws,laws[power],laws[skew],(base+laws[best])/2],axis=1)
        assert (p>0).all() and np.allclose(p.sum(axis=2),1.,rtol=0,atol=1e-12)
        y = np.array([r["y"] for r in rows])
        weeks = [date.fromisoformat(r["id"][:10]).isocalendar()[:2] for r in rows]
        family = 6*len(PAIRS)
        metrics = score_arrays(p,y,weeks,names,family)
        assert abs(metrics[0]["loss"]-receipt["metrics"][0]["loss"])<1e-12
        loss = -np.log(p[np.arange(len(y)),:,y])
        contrasts = {}
        for i,j in PAIRS:
            contrasts[names[j]+"_vs_"+names[i]] = dict(gain_pct=100*(1-loss[:,j].sum()/loss[:,i].sum()),
                intervals_pct=blocks(p[:,[i,j]],y,weeks,family),hac=paired(loss[:,i]-loss[:,j],weeks))
        report[season] = dict(paired=len(y),source=len(games),fixture_sha256=digest,metrics=metrics,contrasts=contrasts,
            earlier_fixtures=sum(len(v[0]) for v in history),coefficients=coefs,prior_objectives=objectives,
            selected=[shapes[j] for j in [power,skew,best]])
        margins = {"|".join((g["date"],g["team1"],g["team2"])):g["score"]["ft"][0]-g["score"]["ft"][1] for g in games}
        history.append((mu,scale,np.array([margins[r["id"]] for r in rows])))
    holm([c["hac"] for r in report.values() for c in r["contrasts"].values()])
    return report


if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2))
