"""Past-season probability-integral-transform recalibration and season-level diagnostics."""
import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
from head_to_head import baseline_seasons
from opponent_strength import blocks, score_arrays
from paired_hac import compare, holm

EDGES = np.linspace(0.,1.,11)
NAMES = ["source_recent_form","all_prior_pit","last_season_pit","half_all_prior_pit"]


def transform(p,counts):
    edges = np.r_[0.,np.cumsum(p)]
    calibrated = np.interp(edges,EDGES,np.r_[0.,np.cumsum(counts+20)/(counts.sum()+200)])
    q = np.diff(calibrated)
    assert (q>0).all() and abs(q.sum()-1)<1e-12
    return q


def contribution(p,y):
    low = sum(p[:y])
    overlap = np.maximum(0,np.minimum(EDGES[1:],low+p[y])-np.maximum(EDGES[:-1],low))
    return overlap/p[y]


def statistics(x):
    u = np.clip(np.sort(x,axis=-1),1e-15,1-1e-15)
    n = u.shape[-1]
    i = np.arange(1,n+1)
    ks = np.maximum(np.max(i/n-u,axis=-1),np.max(u-(i-1)/n,axis=-1))
    cvm = 1/(12*n)+np.sum((u-(2*i-1)/(2*n))**2,axis=-1)
    ad = -n-np.sum((2*i-1)*(np.log(u)+np.log1p(-u[...,::-1])),axis=-1)/n
    return np.stack([ks,cvm,ad],axis=-1)


def run(folder):
    previous,total,report = np.zeros(10),np.zeros(10),{}
    diagnostics = []
    for i,(season,games,rows,digest,receipt) in enumerate(baseline_seasons(folder)):
        rng = np.random.default_rng(20261210+i)
        models,pits,weeks,current = [],[],[],np.zeros(10)
        for row in rows:
            base = np.array(row["p"])
            all_prior = transform(base,total) if total.sum() else base
            last = transform(base,previous) if previous.sum() else base
            p = np.array([base,all_prior,last,(base+all_prior)/2])
            models.append(p)
            y = row["y"]
            pits.append(p[:,:y].sum(axis=1)+rng.random()*p[:,y])
            current += contribution(base,y)
            weeks.append(date.fromisoformat(row["id"][:10]).isocalendar()[:2])
        y,p = np.array([r["y"] for r in rows]),np.array(models)
        metrics = score_arrays(p,y,weeks,NAMES,24)
        assert abs(metrics[0]["loss"]-receipt["metrics"][0]["loss"])<1e-12
        losses = -np.log(p[np.arange(len(y)),:,y])
        contrasts = {}
        for b,c in [(0,1),(0,2),(0,3),(1,2)]:
            delta = losses[:,b]-losses[:,c]
            hac = compare(delta,weeks) if np.max(abs(delta))>1e-12 else dict(mean_loss_advantage=0.,standard_error=0.,raw_two_sided_p=1.)
            contrasts[NAMES[c]+"_vs_"+NAMES[b]] = dict(gain_pct=100*(1-losses[:,c].sum()/losses[:,b].sum()),
                intervals_pct=blocks(p[:,[b,c]],y,weeks,24),hac=hac)
        observed = statistics(np.array(pits).T)
        hits = np.zeros_like(observed)
        for _ in range(100):
            null = statistics(rng.random((200,len(rows))))
            hits += np.sum(null[:,None,:]>=observed,axis=0)
        tests = []
        for m,name in enumerate(NAMES):
            for k,stat in enumerate(["ks","cvm","anderson_darling"]):
                item = dict(model=name,test=stat,value=observed[m,k],upper_tail_p=(hits[m,k]+1)/20001)
                tests.append(item)
                diagnostics.append(item)
        assert abs(current.sum()-len(rows))<1e-9
        report[season] = dict(source=len(games),paired=len(rows),fixture_sha256=digest,metrics=metrics,contrasts=contrasts,
            prior_total=round(total.sum()),prior_latest=round(previous.sum()),expected_pit_bin_counts=current.tolist(),uniformity=tests)
        total += current
        previous = current
    holm([c["hac"] for r in report.values() for c in r["contrasts"].values()])
    proxy = [dict(raw_two_sided_p=t["upper_tail_p"]) for t in diagnostics]
    holm(proxy)
    for item,r in zip(diagnostics,proxy):
        item["holm_p"] = r["holm_p"]
    return report


if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2))
