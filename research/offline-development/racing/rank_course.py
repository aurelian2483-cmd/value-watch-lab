"""Equal-race rank association of candidate strengths with official eligible finishing orders."""
import json
import sys
from collections import defaultdict
from pathlib import Path
import numpy as np
from scipy.stats import kendalltau,rankdata
from course_history import evaluate

NAMES = ["nested_going","distance","course","course_distance"]


def run(path,previous):
    days = defaultdict(list)
    constants = np.zeros(4,dtype=int)
    def observe(day,rid,runners,logits,shifts):
        target = -np.array([int(r["result"]) for r in runners])
        ranks = rankdata(target)
        results = []
        for j,score in enumerate([logits,*[logits+shifts[n][rid][0] for n in NAMES[1:]]]):
            if np.ptp(score)==0:
                constants[j] += 1
                results.append([0.,0.])
            else:
                results.append([np.corrcoef(rankdata(score),ranks)[0,1],kendalltau(score,target).statistic])
        days[day].append(results)
    receipt = evaluate(path,previous,observe)
    ordered = [np.array(days[d]) for d in sorted(days)]
    totals = np.array([v.sum(axis=0) for v in ordered])
    counts = np.array([len(v) for v in ordered])
    assert len(counts)==120 and counts.sum()==receipt["distance"]["coverage"]["paired_races"]
    point = totals.sum(axis=0)/counts.sum()
    rng = np.random.default_rng(20261211)
    starts = rng.integers(120,size=(20000,30))
    idx = ((starts[:,:,None]+np.arange(4))%120).reshape(-1,120)
    weights = np.array([np.bincount(x,minlength=120) for x in idx])
    boot = (weights@totals.reshape(120,-1)/(weights@counts)[:,None]).reshape(-1,4,2)
    return dict(races=int(counts.sum()),metrics=["spearman","kendall_tau_b"],constant_races=constants.tolist(),
        mean_correlations=dict(zip(NAMES,point.tolist())),adjusted_difference_bounds={n:np.quantile(boot[:,j]-boot[:,0],
        [.025/12,1-.025/12],axis=0).T.tolist() for j,n in enumerate(NAMES) if j})


if __name__=="__main__":
    print(json.dumps({k:run(Path(sys.argv[1]),flag) for k,flag in [("earlier",True),("later",False)]},indent=2))
