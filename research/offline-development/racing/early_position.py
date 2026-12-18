"""Historical first sectional ranking, conditional on the horse's prior distance."""
import json
import sys
from collections import Counter, defaultdict
from itertools import groupby
from pathlib import Path

import numpy as np
from hong_kong import load, run, top_four

def features(races):
    history = defaultdict(lambda:np.zeros(2))
    stored,coverage = {},Counter()
    for day,events in groupby(races,key=lambda r:r[0]):
        updates = defaultdict(lambda:np.zeros(2))
        for _,rid,race,runners in events:
            keys = [(r["horse_id"],race["distance"]) for r in runners]
            prior = np.asarray([history[k] for k in keys])
            stored[rid] = ((prior[:,0]+2.5)/(prior[:,1]+5)-.5,prior[:,1])
            seq = [r["position_sec1"] for r in runners]
            n = len(seq)
            if not all(s.isdigit() for s in seq) or sorted(map(int,seq))!=list(range(1,n+1)):
                coverage["skipped_sectional_races"] += 1
                continue
            coverage["accepted_sectional_races"] += 1
            for key,s in zip(keys,seq):
                updates[key] += [(n-int(s))/(n-1),1]
        for key,value in updates.items():
            history[key] += value
    return stored,coverage

def analyze(path, feature_fn=features, label="plus_prior_sectional", prior_count="runners_with_prior_same_distance_sectional",
            base_offsets=None, base_label="going_draw", observe_loss=None, through=None, comparisons=2, challenger_four=None, challenger_ranks=None):
    races = load(path)[0]
    offsets,coverage = feature_fn(races if through is None else [r for r in races if r[0]<=through])
    daily = defaultdict(lambda:np.zeros((2,2)))
    bins = np.zeros((2,2,10,3))
    brier = np.zeros((2,2))
    def record(day,race,logits,ranks,old_loss):
        offset,previous = offsets[race["race_id"]]
        coverage["paired_runners"] += len(ranks)
        coverage["paired_races"] += 1
        coverage[prior_count] += int((previous>0).sum())
        if base_offsets is not None:
            logits = logits + base_offsets[race["race_id"]][0]
        for model,values in enumerate([logits,logits+offset]):
            weights = np.exp(values)
            if model and challenger_ranks is not None:
                probs = challenger_ranks(values)
            else:
                probs = [weights/weights.sum(),(challenger_four(weights,race["race_id"]) if model and challenger_four else top_four(weights))]
            labels = [ranks==1,ranks<=4]
            losses = [-np.log(probs[0][labels[0]][0]),-np.where(labels[1],np.log(probs[1]),np.log1p(-probs[1])).mean()]
            if model==0 and base_offsets is None:
                np.testing.assert_allclose(losses,old_loss,rtol=0,atol=1e-12)
            daily[day][model] += losses
            if observe_loss is not None:
                observe_loss(day, model, losses)
            for k,(p,y) in enumerate(zip(probs,labels)):
                error = (p-y)**2
                brier[model,k] += error.mean() if k else error.sum()
                idx = np.minimum((10*p).astype(int),9)
                bins[model,k] += np.stack([np.bincount(idx,weights=w,minlength=10) for w in (None,p,y)],axis=1)
    original = run(path,observe_strengths=record,through=through)
    assert coverage["paired_races"]==original["sample"]["scored_races"]
    totals = np.array([daily[d] for d in sorted(daily)])
    assert len(totals)==120
    rng = np.random.default_rng(20261201)
    starts = rng.integers(120,size=(20000,30))
    indices = ((starts[:,:,None]+np.arange(4))%120).reshape(-1,120)
    freq = np.stack([np.bincount(row,minlength=120) for row in indices])
    boot = (freq@totals.reshape(120,-1)).reshape(-1,2,2)
    sums = totals.sum(axis=0)
    report = {}
    for k,name in enumerate(["win","top_four"]):
        gains = 100*(1-boot[:,1,k]/boot[:,0,k])
        scores = {}
        for i,model in enumerate([base_label,label]):
            n,p,y = bins[i,k].T
            scores[model] = dict(loss=sums[i,k]/coverage["paired_races"],brier=brier[i,k]/coverage["paired_races"],
                                 runner_ece=np.abs(p-y).sum()/n.sum())
        report[name] = dict(metrics=scores,gain_pct=100*(1-sums[1,k]/sums[0,k]),
                            adjusted_date_interval_pct=np.quantile(gains,[.025/comparisons,1-.025/comparisons]).tolist())
    return dict(coverage=coverage,development=report)

if __name__=="__main__":
    print(json.dumps(analyze(Path(sys.argv[1])),indent=2))
