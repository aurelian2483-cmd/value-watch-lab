"""Fit a single win-temperature on earlier race dates, score win and top four together."""
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.optimize import minimize_scalar
from scipy.special import logsumexp
from hong_kong import load,run,top_four
from jockey_form import features

def fit(history):
    def objective(log_scale):
        scale = np.exp(log_scale)
        return sum(logsumexp(scale*strength)-scale*strength[winner] for strength,winner in history)+2*log_scale**2
    res = minimize_scalar(objective,bounds=(-1.5,1.5),method="bounded")
    if not res.success:
        raise ArithmeticError(res.message)
    return float(np.exp(res.x))

def analyze(path):
    offsets,_ = features(load(path)[0])
    dates = defaultdict(list)
    def record(day,race,logits,ranks,old_loss):
        dates[day].append((logits,logits+offsets[race["race_id"]][0],ranks,old_loss))
    run(path,observe_strengths=record)
    days = sorted(dates)
    assert len(days)==120
    history,base_history = [],[]
    bins = np.zeros((4,2,10,3))
    brier = np.zeros((4,2))
    paired = 0
    runners = 0
    scales,losses = [],[]
    for i,day in enumerate(days):
        if i>=60 and (i-60)%20==0:
            scale = fit(history)
            base_scale = fit(base_history)
            scales.append(dict(before_day=day,prior_races=len(history),inverse_temperature=scale,base_inverse_temperature=base_scale))
        total = np.zeros((4,2))
        for base,jockey,rank,old in dates[day]:
            if i>=60:
                paired += 1
                runners += len(rank)
                for j,logits in enumerate([base,jockey,scale*jockey,base_scale*base]):
                    weights = np.exp(logits-logits.max())
                    win = weights/weights.sum()
                    four = top_four(weights)
                    y = rank<=4
                    loss = np.array([-np.log(win[rank==1][0]),-np.where(y,np.log(four),np.log1p(-four)).mean()])
                    if j==0:
                        np.testing.assert_allclose(loss,old,rtol=0,atol=1e-12)
                    total[j] += loss
                    for k,(p,target) in enumerate([(win,rank==1),(four,y)]):
                        err = (p-target)**2
                        brier[j,k] += err.mean() if k else err.sum()
                        idx = np.minimum((p*10).astype(int),9)
                        bins[j,k] += np.stack([np.bincount(idx,weights=w,minlength=10) for w in (None,p,target)],axis=1)
        base_history.extend((b,int(np.flatnonzero(rank==1)[0])) for b,_,rank,_ in dates[day])
        history.extend((j,int(np.flatnonzero(rank==1)[0])) for _,j,rank,_ in dates[day])
        if i>=60:
            losses.append(total)
    arr = np.array(losses)
    starts = np.random.default_rng(20261203).integers(60,size=(20000,15))
    ix = ((starts[:,:,None]+np.arange(4))%60).reshape(-1,60)
    freq = np.stack([np.bincount(r,minlength=60) for r in ix])
    boot = (freq@arr.reshape(60,-1)).reshape(-1,4,2)
    sums = arr.sum(axis=0)
    names = ["going_draw","jockey","calibrated_jockey","calibrated_base"]
    metrics,contrasts = {},{}
    for k,endpoint in enumerate(["win","top_four"]):
        metrics[endpoint] = {}
        contrasts[endpoint] = {}
        for j,name in enumerate(names):
            n,p,y = bins[j,k].T
            metrics[endpoint][name]=dict(loss=sums[j,k]/paired,brier=brier[j,k]/paired,
                runner_ece=np.abs(p-y).sum()/n.sum())
        for a,b in [(0,1),(0,2),(1,2),(0,3),(3,2)]:
            gain = 100*(1-boot[:,b,k]/boot[:,a,k])
            contrasts[endpoint][names[b]+"_vs_"+names[a]]=dict(gain_pct=100*(1-sums[b,k]/sums[a,k]),
                interval_pct=np.quantile(gain,[.025/10,1-.025/10]).tolist())
    return dict(eligible_parent=len(history),training_only=len(history)-paired,scored_dates=60,paired_races=paired,
                paired_runners=runners,scales=scales,metrics=metrics,contrasts=contrasts)

if __name__=="__main__":
    print(json.dumps(analyze(Path(sys.argv[1])),indent=2))
