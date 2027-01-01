"""Interval Weibull sensitivity at game boundaries with administrative censoring."""
import json
import sys
from pathlib import Path
import numpy as np
from scipy.optimize import minimize
from round_break import cohort,groups,counts,law


def probabilities(theta,group):
    logscale,logshape=theta[:2]
    if len(theta)==3:
        logscale+=theta[2]*group
    integrated=np.r_[0.,np.exp(np.exp(logshape)*(np.log(np.arange(1,5))-logscale))]
    s=np.exp(-integrated)
    return np.r_[s[:-1]*(-np.expm1(-np.diff(integrated))),s[-1]]


def fit(hist,stratified):
    def cost(theta):
        p=np.stack([probabilities(theta,k) for k in (0,1)])
        # Weak shrinkage for the round effect; shape and baseline scale use the bounded MLE.
        if np.any(p<=0):
            return 1e12
        return -np.sum(hist*np.log(p))+(2*theta[2]**2 if stratified else 0)
    bounds=[(0.,3.),(-1.,1.)]+([(-.8,.8)] if stratified else [])
    opt=minimize(cost,[1.5,0.]+([0.] if stratified else []),bounds=bounds,method="L-BFGS-B")
    assert opt.success
    return opt.x


def run(folder):
    past=np.zeros((2,5))
    out={}
    for year in range(2011,2015):
        ids,y=cohort(folder,year,include_ids=True)
        g=groups(folder,year,ids)
        if past.sum():
            risk=np.cumsum(past.sum(axis=0)[::-1])[::-1][:4]
            common=(past[:,:4].sum()+1)/(risk.sum()+2)
            control=law((past[:,:4].sum(axis=0)+10*common)/(risk+10))
            fitted=[fit(past,k) for k in (False,True)]
            models=np.stack([np.tile(control,(len(y),1))]+[
                  np.array([probabilities(params,k) for k in g]) for params in fitted],axis=1)
            assert np.allclose(models.sum(axis=2),1) and np.all(models>0)
            losses=-np.log(models[np.arange(len(y)),:,y])
            totals=losses.sum(axis=0)
            sample=np.random.default_rng(270101+year).integers(len(y),size=(20000,len(y)))
            sums=losses[sample].sum(axis=1)
            error=models-np.eye(5)[y,None,:]
            out[year]=dict(n=len(y),training=int(past.sum()),parameters=[p.tolist() for p in fitted],
                         loss=losses.mean(axis=0).tolist(),brier=(error**2).sum(axis=2).mean(axis=0).tolist(),
                         class_bias=error.mean(axis=0).tolist(),contrasts={
                         f"{i}_vs_{j}":dict(gain_pct=100*(1-totals[i]/totals[j]),interval=np.quantile(
                         100*(1-sums[:,i]/sums[:,j]),[.025/12,1-.025/12]).tolist())
                         for i,j in [(1,0),(2,0),(2,1)]})
        past+=counts(y,g)
    return out


if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2,allow_nan=False))
