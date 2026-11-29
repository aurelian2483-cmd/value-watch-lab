"""Exploratory course-stratified draw diagnostic using frozen Hong Kong forecasts."""
import json
import sys
from collections import Counter,defaultdict
from pathlib import Path
import numpy as np
from hong_kong import run

def analyze(path):
    counts=Counter()
    by_date=defaultdict(lambda:np.zeros((2,2,2)))
    race_dates=[set(),set()]
    def collect(day,race,n,losses):
        totals=by_date[day]
        if race["venue"]!="ST" or race["surface"]!="0" or race["distance"] not in ("1000","1200"):
            return
        group=int(race["distance"]=="1200")
        race_dates[group].add(day)
        counts[group,"races"]+=1
        counts[group,"runners"]+=n
        totals[group]+=np.array(losses[2:4])
    overall=run(path,collect)
    assert len(by_date)==120
    arr=np.array([by_date[k] for k in sorted(by_date)])
    starts=np.random.default_rng(20261129).integers(120,size=(20000,30))
    indices=((starts[:,:,None]+np.arange(4))%120).reshape(-1,120)
    freq=np.stack([np.bincount(i,minlength=120) for i in indices])
    boot=(freq@arr.reshape(120,-1)).reshape(-1,2,2,2)
    point=arr.sum(axis=0)
    valid=(boot[:,:,0,:]>0).all(axis=(1,2))
    draws=100*(1-boot[valid,:,1,:]/boot[valid,:,0,:])
    gains=100*(1-point[:,1,:]/point[:,0,:])
    def interval(v): return np.quantile(v,[.025/6,1-.025/6]).tolist()
    result={}
    for i,distance in enumerate(("1000","1200")):
        result[distance]=dict(races=counts[i,"races"],runners=counts[i,"runners"],observed_dates=len(race_dates[i]),
            endpoints={name:dict(relative_draw_gain_pct=gains[i,k],interval_pct=interval(draws[:,i,k]),
                going_log_loss=point[i,0,k]/counts[i,"races"],with_draw_log_loss=point[i,1,k]/counts[i,"races"])
                for k,name in enumerate(("win","top_four"))})
    return dict(sample=overall["sample"],course_samples=result,bootstrap_valid=int(valid.sum()),
        difference_1200_minus_1000_points={name:dict(estimate=gains[1,k]-gains[0,k],
            interval=interval(draws[:,1,k]-draws[:,0,k])) for k,name in enumerate(("win","top_four"))})
if __name__=="__main__":
    print(json.dumps(analyze(Path(sys.argv[1])),indent=2))
