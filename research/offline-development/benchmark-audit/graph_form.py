"""Compare stationary opponent credit, one step, and time-weighted scoring residuals."""
import json
import sys
from collections import defaultdict,deque
from datetime import date
from itertools import groupby
from pathlib import Path

import numpy as np
from scipy.stats import poisson
from colley_football import distribution,PRIOR
from count_updates import K,outcomes
from head_to_head import baseline_seasons
from opponent_strength import HERE,blocks,score_arrays
from paired_hac import compare,holm
from rank_walk import RankWalk,gaps

NAMES = ["source_recent_form","single_step","pagerank","half_rank","gamma_365","decayed_gamma","half_decayed"]


def run(folder):
    graph,history,report = RankWalk(),deque(),{}
    old = json.loads((HERE/"count_updates_results.json").read_text())
    pairs = [(0,j) for j in (1,2,3,5,6)]+[(1,2),(4,5)]
    family = 6*len(pairs)
    for season,games,rows,digest,receipt in baseline_seasons(folder):
        ref = {r["id"]:r for r in rows}
        forecasts = {}
        for stamp,cohort in groupby(sorted(games,key=lambda g:g["date"]),key=lambda g:g["date"]):
            day = date.fromisoformat(stamp)
            batch = list(cohort)
            ranks = graph.ratings(day)
            while history and (day-history[0][0]).days>365:
                history.popleft()
            totals = defaultdict(lambda:np.zeros((2,2)))
            for past,team,opp,observed,rate in history:
                age = (day-past).days
                assert age>0
                increment = np.outer([1.,2**(-age/90.)],[observed,rate])
                totals["score",team] += increment
                totals["allow",opp] += increment
            for g in batch:
                h,a = g["team1"],g["team2"]
                key = "|".join((stamp,h,a))
                if key in ref:
                    row = ref[key]
                    base = np.array(row["p"])
                    one,rank = (distribution(x/4,PRIOR) for x in gaps(ranks,h,a))
                    means = []
                    for team,opp,rate in zip((h,a),(a,h),row["rates"]):
                        attack = 12+totals["score",team]
                        allow = 12+totals["allow",opp]
                        means.append(rate*np.sqrt((attack[:,0]/attack[:,1])*(allow[:,0]/allow[:,1])))
                    fixed,decay = [outcomes(poisson.pmf(K,mu[:,None])) for mu in np.array(means).T]
                    forecasts[key] = [base,one,rank,(rank+base)/2,fixed,decay,(decay+base)/2]
            for g in batch:
                h,a = g["team1"],g["team2"]
                hg,ag = g["score"]["ft"]
                graph.add(day,h,a,(hg>ag)-(hg<ag))
                key = "|".join((stamp,h,a))
                if key in ref:
                    rh,ra = ref[key]["rates"]
                    history.extend([(day,h,a,hg,rh),(day,a,h,ag,ra)])
        assert forecasts.keys()==ref.keys()
        p = np.array([forecasts[k] for k in ref])
        y = np.array([r["y"] for r in rows])
        weeks = [date.fromisoformat(k[:10]).isocalendar()[:2] for k in ref]
        metrics = score_arrays(p,y,weeks,NAMES,family)
        assert abs(metrics[0]["loss"]-receipt["metrics"][0]["loss"])<1e-12
        assert abs(metrics[4]["loss"]-old[season]["metrics"][2]["loss"])<1e-12
        loss = -np.log(p[np.arange(len(y)),:,y])
        contrasts = {NAMES[c]+"_vs_"+NAMES[b]:dict(gain_pct=100*(1-loss[:,c].sum()/loss[:,b].sum()),
            intervals_pct=blocks(p[:,[b,c]],y,weeks,family),hac=compare(loss[:,b]-loss[:,c],weeks)) for b,c in pairs}
        report[season] = dict(paired=len(rows),source=len(games),fixture_sha256=digest,metrics=metrics,contrasts=contrasts)
    holm([v["hac"] for s in report.values() for v in s["contrasts"].values()])
    return report


if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2))
