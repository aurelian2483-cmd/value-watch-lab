"""Club-season diagnostics on dated pre-match scoring residuals; Gaussian reference simulations."""
import json
import sys
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

import numpy as np
from head_to_head import baseline_seasons
from paired_hac import holm


def stats(level):
    inc = np.diff(level,axis=1)
    def center(x):
        return x-x.mean(axis=1,keepdims=True)
    x,z,y = map(center,[level[:,1:-1],inc[:,:-1],inc[:,1:]])
    def partial(v):
        return v-z*((v*z).sum(axis=1)/(z*z).sum(axis=1))[:,None]
    a,b = partial(x),partial(y)
    xx = (a*a).sum(axis=1)
    slope = (a*b).sum(axis=1)/xx
    residual = b-a*slope[:,None]
    adf = slope*np.sqrt(xx*(a.shape[1]-3)/np.sum(residual**2,axis=1))
    u = center(level)
    n = level.shape[1]
    longvar = np.mean(u*u,axis=1)
    for k in (1,2):
        longvar += 2*(1-k/3)*np.sum(u[:,k:]*u[:,:-k],axis=1)/n
    kpss = np.sum(u.cumsum(axis=1)**2,axis=1)/(n*n*longvar)
    d = center(inc)
    m = n-1
    vr = np.sum((d[:,1:]+d[:,:-1])**2,axis=1)/(2*(m-1)*(1-2/m))/np.var(d,axis=1,ddof=1)
    return adf,kpss,vr


@lru_cache(None)
def reference(n):
    rng = np.random.default_rng(20261214+n)
    batches = []
    for _ in range(100):
        normal = rng.normal(size=(500,n))
        walk = normal.cumsum(axis=1)
        adf,_,vr = stats(walk)
        _,kpss,_ = stats(normal)
        batches.append([adf,kpss,vr])
    return np.sort(np.concatenate(batches,axis=1),axis=1)


def run(folder):
    tests = []
    for season,games,rows,digest,_ in baseline_seasons(folder):
        scores = {"|".join((g["date"],g["team1"],g["team2"])):g["score"]["ft"] for g in games}
        clubs = defaultdict(list)
        for row in rows:
            for t,mu,obs in zip(row["id"].split("|")[1:],row["rates"],scores[row["id"]]):
                clubs[t].append((row["id"][:10],(obs-mu)/np.sqrt(mu)))
        for club,series in sorted(clubs.items()):
            stamps,values = zip(*series)
            assert list(stamps)==sorted(set(stamps))
            statistics = stats(np.array([values]))
            for name,v,ref in zip(["ADF_lag1","KPSS_lag2","variance_ratio_2"],statistics,reference(len(values))):
                value = float(v[0])
                assert np.isfinite(value)
                low = (1+np.searchsorted(ref,value,side="right"))/(1+len(ref))
                high = (1+len(ref)-np.searchsorted(ref,value,side="left"))/(1+len(ref))
                p = low if name=="ADF_lag1" else high if name=="KPSS_lag2" else min(1.,2*min(low,high))
                tests.append(dict(season=season,club=club,n=len(series),statistic=name,value=value,
                    gaussian_reference_p=p,fixture_sha256=digest))
    proxies = [dict(raw_two_sided_p=t["gaussian_reference_p"]) for t in tests]
    holm(proxies)
    for row,test in zip(tests,proxies):
        row["holm_p"] = test["holm_p"]
    return tests


if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2))
