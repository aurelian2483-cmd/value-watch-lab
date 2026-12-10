"""Adjust benchmark log scoring rates following dated within-team residual surprises."""
import json
import sys
from datetime import date
from itertools import groupby
from pathlib import Path

import numpy as np
from head_to_head import baseline_seasons
from opponent_strength import blocks, score_arrays
from paired_hac import compare, holm
from particle_alarm import shifted_recent_form
from robust_errors import NAMES, RecentErrors

MODELS = ["source_recent_form",*NAMES,"reverse_mad","half_percentile"]
PAIRS = [(0,j) for j in range(1,6)]+[(1,2),(1,3),(2,3)]
FAMILY = len(PAIRS)*6


def run(folder):
    history, report = RecentErrors(),{}
    for season,games,rows,digest,receipt in baseline_seasons(folder):
        goals = {"|".join((g["date"],g["team1"],g["team2"])):g["score"]["ft"] for g in games}
        models,weeks,eligible,affected = [],[],[],[]
        for stamp,group in groupby(rows,key=lambda r:r["id"][:10]):
            day = date.fromisoformat(stamp)
            pending = []
            for row in group:
                teams = row["id"].split("|")[1:]
                signals,ready = zip(*(history.signals(day,t) for t in teams))
                shifts = np.array(signals).T
                rate,base = np.array(row["rates"]),np.array(row["p"])
                p = [base]
                for signal in [*shifts,-shifts[1]]:
                    p.append(shifted_recent_form(rate,signal) if np.any(signal) else base)
                models.append([*p,(p[0]+p[3])/2])
                eligible.append(sum(ready))
                affected.append(np.any(shifts!=0,axis=1))
                weeks.append(day.isocalendar()[:2])
                pending.append((teams,rate,row["id"]))
            for teams,rate,key in pending:
                for team,error in zip(teams,(goals[key]-rate)/np.sqrt(rate)):
                    history.append(day,team,error)
        p,y = np.array(models),np.array([r["y"] for r in rows])
        metrics = score_arrays(p,y,weeks,MODELS,FAMILY)
        assert abs(metrics[0]["loss"]-receipt["metrics"][0]["loss"])<1e-12
        loss = -np.log(p[np.arange(len(y)),:,y])
        contrasts = {}
        for b,c in PAIRS:
            delta = loss[:,b]-loss[:,c]
            hac = compare(delta,weeks) if np.any(delta) else dict(mean_loss_advantage=0.,standard_error=0.,raw_two_sided_p=1.)
            contrasts[MODELS[c]+"_vs_"+MODELS[b]] = dict(gain_pct=100*(1-loss[:,c].sum()/loss[:,b].sum()),
                hac=hac,intervals_pct=blocks(p[:,[b,c]],y,weeks,FAMILY))
        report[season] = dict(fixture_sha256=digest,paired=len(y),source=len(games),metrics=metrics,contrasts=contrasts,
            clubs_ready_per_match=np.bincount(eligible,minlength=3).tolist(),affected=dict(zip(NAMES,np.sum(affected,axis=0).tolist())))
    holm([c["hac"] for r in report.values() for c in r["contrasts"].values()])
    return report


if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2))
