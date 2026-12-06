"""Damped Holt trend versus identical team residuals smoothed with levels alone."""
import json
import sys
from datetime import date
from itertools import groupby
from pathlib import Path

import numpy as np
from scipy.stats import poisson
from count_updates import K,outcomes
from head_to_head import baseline_seasons
from opponent_strength import score_arrays,blocks
from paired_hac import compare,holm


def run(folder):
    states,report = {},{}
    names = ["source_recent_form","residual_level","holt_damped","half_holt"]
    for season,games,rows,digest,receipt in baseline_seasons(folder):
        goals = {"|".join((g["date"],g["team1"],g["team2"])):g["score"]["ft"] for g in games}
        p,weeks = [],[]
        for stamp,cohort in groupby(rows,key=lambda r:r["id"][:10]):
            day = date.fromisoformat(stamp)
            updates = {}
            for r in cohort:
                _,h,a = r["id"].split("|")
                means = []
                for team,opp,rate,observed in zip((h,a),(a,h),r["rates"],goals[r["id"]]):
                    estimates = []
                    error = (observed-rate)/np.sqrt(rate)
                    for key in (("scored",team),("allowed",opp)):
                        past,smooth,level,trend = states.get(key,(None,0.,0.,0.))
                        if past and (day-past).days>365:
                            smooth,level,trend = 0.,0.,0.
                        assert (past is None or past<day) and key not in updates
                        ahead = level+.8*trend
                        estimates.append([smooth,ahead])
                        new_level = .15*error+.85*ahead
                        updates[key] = day,.15*error+.85*smooth,new_level,.08*(new_level-level)+.92*.8*trend
                    means.append(np.clip(rate+np.sqrt(rate)*np.mean(estimates,axis=0),.15,4))
                level,holt = [outcomes(poisson.pmf(K,mu[:,None])) for mu in np.array(means).T]
                base = np.array(r["p"])
                p.append([base,level,holt,(holt+base)/2])
                weeks.append(day.isocalendar()[:2])
            states.update(updates)
        p = np.array(p)
        y = np.array([r["y"] for r in rows])
        metrics = score_arrays(p,y,weeks,names,24)
        assert abs(metrics[0]["loss"]-receipt["metrics"][0]["loss"])<1e-12
        loss = -np.log(p[np.arange(len(y)),:,y])
        contrasts = {names[j]+"_vs_"+names[i]:dict(gain_pct=100*(1-loss[:,j].sum()/loss[:,i].sum()),
            intervals_pct=blocks(p[:,[i,j]],y,weeks,24),hac=compare(loss[:,i]-loss[:,j],weeks))
            for i,j in [(0,1),(0,2),(0,3),(1,2)]}
        report[season] = dict(paired=len(y),source=len(games),fixture_sha256=digest,metrics=metrics,contrasts=contrasts)
    holm([v["hac"] for s in report.values() for v in s["contrasts"].values()])
    return report


if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2))
