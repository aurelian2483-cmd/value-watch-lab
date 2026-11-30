"""Common-support rail and field-size sensitivity for the two inspected sprint groups."""
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from hong_kong import run

def analyze(path):
    counts = defaultdict(Counter)
    days = defaultdict(list)
    def collect(day,race,n,losses):
        sample = days[day]
        if race["venue"]!="ST" or race["surface"]!="0" or race["distance"] not in ["1000","1200"]:
            return
        dist = int(race["distance"]=="1200")
        key = (race["config"],"5-10" if n<=10 else "11-12" if n<=12 else "13+")
        counts[key][dist] += 1
        sample.append((key,dist,np.asarray(losses[2:4]).ravel()))
    original = run(path,collect)
    keys = sorted(k for k,c in counts.items() if min(c[0],c[1])>=5)
    assert keys and len(days)==120
    # Fix the target distribution from the pooled eligible race counts in the overlap cells.
    weights = np.array([sum(counts[k].values()) for k in keys],float)
    weights /= weights.sum()
    daily = np.zeros((len(days),len(keys),2,5))
    for d,day in enumerate(sorted(days)):
        for key,dist,loss in days[day]:
            if key in keys:
                daily[d,keys.index(key),dist] += np.r_[1.,loss]
    def summary(totals):
        losses = totals[:,:,:,1:] / totals[:,:,:,:1]
        standardized = np.einsum("s,bsdk->bdk",weights,losses)
        return 100*(1-standardized[:,:,2:]/standardized[:,:,:2])
    point = summary(daily.sum(axis=0)[None])[0]
    rng = np.random.default_rng(20261130)
    starts = rng.integers(120,size=(20000,30))
    indices = ((starts[:,:,None]+np.arange(4))%120).reshape(-1,120)
    freq = np.stack([np.bincount(row,minlength=120) for row in indices])
    boot = (freq@daily.reshape(120,-1)).reshape(-1,len(keys),2,5)
    valid = (boot[:,:,:,0]>0).all(axis=(1,2))
    draws = summary(boot[valid])
    def value(est,samples):
        return dict(estimate=est,adjusted_interval=np.quantile(samples,[.025/6,1-.025/6]).tolist())
    def endpoints(est,samples):
        return {name:value(est[i],samples[:,i]) for i,name in enumerate(["win","top_four"])}
    return dict(parent=original["sample"],strata=[dict(config=k[0],field=k[1],n1000=v[0],n1200=v[1],
        included=k in keys) for k,v in sorted(counts.items())],
        valid_bootstrap=int(valid.sum()),attempted=len(valid),
        gain_pct={distance:endpoints(point[i],draws[:,i]) for i,distance in enumerate(["1000","1200"])},
        difference_percentage_points=endpoints(point[1]-point[0],draws[:,1]-draws[:,0]))

if __name__=="__main__":
    print(json.dumps(analyze(Path(sys.argv[1])),indent=2))
