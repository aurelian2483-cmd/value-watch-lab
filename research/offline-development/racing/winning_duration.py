"""Conditional winning-time distributions on the two inspected Hong Kong windows."""
import hashlib
import json
import sys
from collections import Counter, defaultdict
from itertools import groupby
from pathlib import Path

import numpy as np
from scipy.special import ndtr, ndtri
from hong_kong import load


def score(sample, y):
    x = np.sort(sample)
    n = len(x)
    # Half the expected absolute difference of two independent empirical draws.
    half_gini = np.dot(2*np.arange(n)+1-n, x)/n**2
    empirical = np.abs(x-y).mean()-half_gini
    log_x = np.log(x)
    mu, sigma = log_x.mean(), log_x.std()
    assert sigma > 0
    z = (np.log(y)-mu)/sigma
    m = np.exp(mu+sigma**2/2)
    parametric = y*(2*ndtr(z)-1)+m*(1-2*ndtr(z-sigma))-m*(2*ndtr(sigma/np.sqrt(2))-1)
    low, high = np.quantile(x,[.1,.9])
    return [empirical, parametric, float(low<=y<=high), float(abs(z)<=ndtri(.9)),
            abs(y-np.median(x)), abs(y-np.exp(mu))]


def run(path):
    races,_ = load(path)
    days = sorted({r[0] for r in races})
    history = defaultdict(list)
    windows = [[],[]]
    keys = [[],[]]
    counts = [Counter(),Counter()]
    for day,group in groupby(races,key=lambda r:r[0]):
        changes, scores = [], []
        period = int(day >= days[-120])
        for _,rid,r,rs in group:
            winner = next(a for a in rs if a["result"]=="1")
            y = float(winner["finish_time"])
            assert np.isfinite(y) and y>0
            factors = tuple(r[k] for k in ["distance","surface","venue","config","going"])
            if day >= days[-240]:
                for length in (5,4,3,2,1):
                    sample = history[factors[:length]]
                    if len(sample)>=12:
                        scores.append(score(sample,y))
                        counts[period][length]+=1
                        keys[period].append(rid)
                        break
                else:
                    counts[period]["missing"]+=1
            changes.append((factors,y))
        for factors,y in changes:
            for length in range(1,6):
                history[factors[:length]].append(y)
        if scores:
            windows[period].append([len(scores),*np.sum(scores,axis=0)])
    out = []
    for i,dayscores in enumerate(windows):
        a = np.array(dayscores)
        assert len(a)==120
        totals = a.sum(axis=0)
        values = totals[1:]/totals[0]
        rng = np.random.default_rng(161216+i)
        starts = rng.integers(120,size=(20000,30))
        draw = (starts[:,:,None]+np.arange(4))%120
        s = a[draw].sum(axis=(1,2))
        gains = 100*(1-s[:,2]/s[:,1])
        out.append(dict(n=int(totals[0]), matched_race_sha256=hashlib.sha256("\n".join(keys[i]).encode()).hexdigest(),
            context_counts=dict(counts[i]),empirical_crps=values[0],lognormal_crps=values[1],
            relative_crps_gain=100*(1-values[1]/values[0]),adjusted_interval=np.quantile(gains,[.0125,.9875]).tolist(),
            empirical_80_coverage=values[2],lognormal_80_coverage=values[3],
            empirical_median_mae=values[4],lognormal_median_mae=values[5]))
    return out


if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2))
