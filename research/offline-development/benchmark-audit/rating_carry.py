"""Ablate offseason retention and source pooling in the chronological skill ratings."""
import json
import sys
from datetime import date
from itertools import groupby
from pathlib import Path
import numpy as np
from head_to_head import baseline_seasons
from gaussian_rating import Ratings
from opponent_strength import blocks,score_arrays
from paired_hac import compare,holm

NAMES = ["source_recent_form","rating_reset","half_reset","rating_carry","half_carry","quarter_carry","prior_weight"]
PAIRS = [(0,j) for j in (3,4,5,6)]+[(1,3),(2,4),(4,6)]


def run(folder):
    carry,report = Ratings(),{}
    log_weights = np.zeros(3)
    fractions = np.array([0.,.5,1.])
    ref = json.loads(Path(__file__).with_name("club_strength_results.json").read_text())
    for season,games,rows,digest,receipt in baseline_seasons(folder):
        lookup = {r["id"]:r for r in rows}
        reset = Ratings()
        first = date.fromisoformat(min(g["date"] for g in games))
        for team in list(carry.state):
            mu,v = carry.prior(team,first)
            carry.state[team] = first,.75*mu,.75**2*v+(1-.75**2)*.5
        models,weeks,ids,weights = [],[],[],[]
        for stamp,group in groupby(sorted(games,key=lambda g:g["date"]),key=lambda g:g["date"]):
            day = date.fromisoformat(stamp)
            posterior = np.exp(log_weights-log_weights.max())
            mix = posterior@fractions/posterior.sum()
            pending = [[],[]]
            evidence = np.zeros(3)
            for g in group:
                teams = g["team1"],g["team2"]
                key = "|".join((stamp,*teams))
                gh,ga = g["score"]["ft"]
                y = 0 if gh>ga else 2 if gh<ga else 1
                forecasts = []
                for state,updates in zip((reset,carry),pending):
                    p,context = state.issue(day,*teams,(-.53,.17))
                    forecasts.append(p)
                    updates.extend(state.factors(context,y))
                if key in lookup:
                    base = np.array(lookup[key]["p"])
                    a,b = forecasts
                    models.append([base,a,(base+a)/2,b,(base+b)/2,.75*base+.25*b,(1-mix)*base+mix*b])
                    evidence += np.log((1-fractions)*base[y]+fractions*b[y])
                    weeks.append(day.isocalendar()[:2])
                    ids.append(key)
                    weights.append(mix)
            for state,updates in zip((reset,carry),pending):
                state.release(day,updates)
            log_weights += .25*evidence
        assert ids == [r["id"] for r in rows]
        y,p = np.array([r["y"] for r in rows]),np.array(models)
        family = 6*len(PAIRS)
        metrics = score_arrays(p,y,weeks,NAMES,family)
        np.testing.assert_allclose([m["loss"] for m in metrics[:3]],
            [ref[season]["metrics"][j]["loss"] for j in (0,5,6)],atol=1e-12,rtol=0)
        loss = -np.log(p[np.arange(len(y)),:,y])
        contrasts = {}
        for b,c in PAIRS:
            delta = loss[:,b]-loss[:,c]
            hac = compare(delta,weeks) if np.max(abs(delta))>1e-12 else dict(mean_loss_advantage=0.,standard_error=0.,raw_two_sided_p=1.)
            contrasts[NAMES[c]+"_vs_"+NAMES[b]] = dict(gain_pct=100*(1-loss[:,c].sum()/loss[:,b].sum()),
                hac=hac,intervals_pct=blocks(p[:,[b,c]],y,weeks,family))
        report[season] = dict(paired=len(rows),source=len(games),fixture_sha256=digest,metrics=metrics,contrasts=contrasts,
            adaptive_weight_first_last=[weights[0],weights[-1]])
    holm([c["hac"] for r in report.values() for c in r["contrasts"].values()])
    return report


if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2))
