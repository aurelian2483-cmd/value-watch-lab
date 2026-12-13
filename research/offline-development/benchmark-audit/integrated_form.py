"""Season-frozen ARIMA(0,1,1) versus MA(1) and categorical transition adjustments."""
import json
import sys
from collections import defaultdict
from datetime import date
from itertools import groupby
from pathlib import Path

import numpy as np
from scipy.optimize import minimize_scalar
from scipy.signal import lfilter
from head_to_head import baseline_seasons
from lag_models import fit
from opponent_strength import HERE,blocks,score_arrays
from outcome_transitions import issue
from paired_hac import compare,holm
from six_seasons import vector

NAMES = ["source_recent_form","frozen_ma","integrated_ma","half_integrated","marginal","transition","half_transition","zero_anchor_integrated"]
PAIRS = [(0,j) for j in range(1,len(NAMES))]+[(1,2),(4,5),(2,7),(0,7)]


def smoothing(history):
    if not history:
        return np.zeros(2)
    selected = []
    for side in range(2):
        def cost(alpha):
            total = 25*alpha**2
            for sequence in history:
                values = sequence[:,side]
                error = lfilter([1.,-1.],[1.,alpha-1.],values)
                total += error@error
            return total
        optimum = minimize_scalar(cost,bounds=(0.,1.),method="bounded")
        assert optimum.success
        selected.append(min([0.,optimum.x,1.],key=cost))
    return np.array(selected)


def run(folder):
    seasons = list(baseline_seasons(folder))
    def observations():
        for season,_,rows,_,_ in seasons:
            for r in rows:
                stamp,h,a = r["id"].split("|")
                yield date.fromisoformat(stamp),season,h,a,r["y"],r["p"]
    categorical = iter(issue(observations(),1))
    archive,report = [],{}
    ref = json.loads((HERE/"lag_models_results.json").read_text())
    for season,games,rows,digest,receipt in seasons:
        ma = fit(archive)[0]
        integrated = fit([np.diff(v,axis=0) for v in archive])[0]
        alpha, level = smoothing(archive), {}
        last, innovations, differences, current = {}, {}, {}, defaultdict(list)
        goals = {"|".join((g["date"],g["team1"],g["team2"])):g["score"]["ft"] for g in games}
        forecasts,weeks = [],[]
        for stamp, group in groupby(rows,key=lambda r:r["id"][:10]):
            pending = {}
            for r in group:
                day,s,y,probs = next(categorical)
                assert day.isoformat()==stamp and s==season and y==r["y"]
                base = probs[0]
                rates = np.array(r["rates"])
                teams = r["id"].split("|")[1:]
                predictions = []
                for team in teams:
                    predictions.append([ma*innovations.get(team,np.zeros(2)),
                        last.get(team,np.zeros(2))+integrated*differences.get(team,np.zeros(2)),level.get(team,np.zeros(2))])
                home,away = np.array(predictions)
                correction = np.stack([(home[:,0]+away[:,1])/2,(away[:,0]+home[:,1])/2],axis=1)
                ordinary,adjusted,anchored = [vector(*mu) for mu in np.clip(rates+np.sqrt(rates)*correction,.15,4)]
                forecasts.append([base,ordinary,adjusted,(base+adjusted)/2,*probs[1:],anchored])
                weeks.append(day.isocalendar()[:2])
                z = (goals[r["id"]]-rates)/np.sqrt(rates)
                for t,v in zip(teams,[z,z[::-1]]):
                    assert t not in pending
                    pending[t] = v
            for t,v in pending.items():
                level[t] = alpha*v+(1-alpha)*level.get(t,np.zeros(2))
                if t in last:
                    differences[t] = v-last[t]-integrated*differences.get(t,np.zeros(2))
                innovations[t] = v-ma*innovations.get(t,np.zeros(2))
                last[t] = v
                current[t].append(v)
        archive.extend(np.array(v) for v in current.values())
        p,y = np.array(forecasts),np.array([r["y"] for r in rows])
        assert (p>0).all() and np.allclose(p.sum(axis=2),1.,atol=1e-12,rtol=0)
        family = len(PAIRS)*6
        metrics = score_arrays(p,y,weeks,NAMES,family)
        for i in [0,1]:
            assert abs(metrics[i]["loss"]-ref[season]["metrics"][i]["loss"])<1e-12
        contrasts = {}
        loss = -np.log(p[np.arange(len(y)),:,y])
        for b,c in PAIRS:
            delta = loss[:,b]-loss[:,c]
            hac = compare(delta,weeks) if max(abs(delta))>1e-13 else dict(mean_loss_advantage=0.,standard_error=0.,raw_two_sided_p=1.)
            contrasts[NAMES[c]+"_vs_"+NAMES[b]] = dict(gain_pct=100*(1-loss[:,c].sum()/loss[:,b].sum()),
                intervals_pct=blocks(p[:,[b,c]],y,weeks,family),hac=hac)
        report[season] = dict(paired=len(y),source=len(games),fixture_sha256=digest,ma=ma.tolist(),
            integrated_ma=integrated.tolist(),zero_anchor_alpha=alpha.tolist(),metrics=metrics,contrasts=contrasts)
    holm([c["hac"] for s in report.values() for c in s["contrasts"].values()])
    return report


if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2))
