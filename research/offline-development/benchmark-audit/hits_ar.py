"""Paired HITS ratings, PageRank controls and residual AR(1) on six inspected seasons."""
import json
import sys
from datetime import date
from itertools import groupby
from pathlib import Path

import numpy as np
from scipy.stats import poisson
from colley_football import distribution,PRIOR
from count_updates import K,outcomes
from head_to_head import baseline_seasons
from hits_rank import Hits
from opponent_strength import HERE,blocks,score_arrays
from paired_hac import compare,holm
from rank_walk import RankWalk,gaps

NAMES = ["source_recent_form","pagerank","half_rank","authority","balanced_hits","half_hits",
         "residual_level","ar1","half_ar1"]
PAIRS = [(0,j) for j in (3,4,5,7,8)]+[(1,3),(1,4),(2,5),(6,7)]


def run(folder):
    graph,hits,state = RankWalk(),Hits(),{}
    sums = np.zeros((2,2))
    counts = np.zeros(2,dtype=int)
    report = {}
    previous = json.loads((HERE/"graph_form_results.json").read_text())
    level_ref = json.loads((HERE/"holt_form_results.json").read_text())
    for season,games,rows,digest,receipt in baseline_seasons(folder):
        ref = {r["id"]:r for r in rows}
        slopes = np.clip(sums[:,0]/(25+sums[:,1]),-.9,.9)
        train = counts.tolist()
        forecasts = {}
        for stamp,cohort in groupby(sorted(games,key=lambda g:g["date"]),key=lambda g:g["date"]):
            day = date.fromisoformat(stamp)
            batch = list(cohort)
            ranked = graph.ratings(day)
            two = hits.ratings(day)
            updates = {}
            for g in batch:
                h,a = g["team1"],g["team2"]
                key = "|".join([stamp,h,a])
                if key not in ref:
                    continue
                base = np.array(ref[key]["p"])
                rank,authority,balanced = [distribution(v/4,PRIOR) for v in [gaps(ranked,h,a)[1],*gaps(two,h,a)]]
                means = []
                for team,opp,rate,obs in zip((h,a),(a,h),ref[key]["rates"],g["score"]["ft"]):
                    predictions = []
                    residual = (obs-rate)/np.sqrt(rate)
                    for j,participant in enumerate((team,opp)):
                        k = (j,participant)
                        past,last,level = state.get(k,(None,0.,0.))
                        active = past is not None and (day-past).days<=365
                        assert (past is None or past<day) and k not in updates
                        if active:
                            sums[j] += [last*residual,last**2]
                            counts[j] += 1
                        else:
                            last = level = 0.
                        predictions.append([level,slopes[j]*last])
                        updates[k] = day,residual,.15*residual+.85*level
                    means.append(np.clip(rate+np.sqrt(rate)*np.mean(predictions,axis=0),.15,4))
                level,ar = [outcomes(poisson.pmf(K,mu[:,None])) for mu in np.array(means).T]
                forecasts[key] = [base,rank,(base+rank)/2,authority,balanced,(base+balanced)/2,level,ar,(ar+base)/2]
            state.update(updates)
            for g in batch:
                hg,ag = g["score"]["ft"]
                for network in (graph,hits):
                    network.add(day,g["team1"],g["team2"],(hg>ag)-(hg<ag))
        assert set(forecasts)==set(ref)
        p = np.array([forecasts[k] for k in ref])
        y = np.array([r["y"] for r in rows])
        assert np.all(p>0) and np.allclose(p.sum(axis=2),1,atol=1e-12,rtol=0)
        weeks = [date.fromisoformat(k[:10]).isocalendar()[:2] for k in ref]
        family = len(PAIRS)*6
        metrics = score_arrays(p,y,weeks,NAMES,family)
        for j,expected in [(0,receipt["metrics"][0]),(1,previous[season]["metrics"][2]),
                           (2,previous[season]["metrics"][3]),(6,level_ref[season]["metrics"][1])]:
            assert abs(metrics[j]["loss"]-expected["loss"])<1e-12
        loss = -np.log(p[np.arange(len(y)),:,y])
        contrasts = {NAMES[c]+"_vs_"+NAMES[b]:dict(gain_pct=100*(1-loss[:,c].sum()/loss[:,b].sum()),
            intervals_pct=blocks(p[:,[b,c]],y,weeks,family),hac=compare(loss[:,b]-loss[:,c],weeks)) for b,c in PAIRS}
        report[season] = dict(fixture_sha256=digest,paired=len(rows),source=len(games),slopes=slopes.tolist(),
            prior_lag_pairs=train,metrics=metrics,contrasts=contrasts)
    holm([v["hac"] for s in report.values() for v in s["contrasts"].values()])
    return report


if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2))
