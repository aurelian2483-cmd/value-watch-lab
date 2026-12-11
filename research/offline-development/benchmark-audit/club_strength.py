"""Season-frozen random-effect variances and date-batched Gaussian performance ratings."""
import json
import sys
from collections import defaultdict
from datetime import date
from itertools import groupby
from pathlib import Path
import numpy as np
from scipy.optimize import minimize_scalar
from head_to_head import baseline_seasons
from gaussian_rating import Ratings,base_thresholds
from six_seasons import run as locked,vector
from opponent_strength import blocks,score_arrays
from paired_hac import compare,holm

NAMES = ["source_recent_form","league_online","club_partial","half_club","davidson_elo","gaussian_rating","half_rating","anchored_rating"]
PAIRS = [(0,j) for j in range(1,len(NAMES))]+[(1,2),(4,5),(5,7)]
FAMILY = 6*len(PAIRS)


def prior_variance(groups):
    if not groups:
        return .04
    n,z = np.array(groups).T
    def objective(t):
        w = 1/(t+1/n)
        common = (w*(z/n)).sum()/(25+w.sum())
        return np.log1p(n*t).sum()+np.sum(w*(z/n-common)**2)+25*common**2+np.log(25+w.sum())
    fit = minimize_scalar(objective,bounds=(0.,1.),method="bounded",options={"xatol":1e-10})
    assert fit.success
    return min([0.,fit.x,1.],key=objective)


def correction(stats,team,t):
    n,z = np.array(list(stats.values())).T if stats else (np.array([]),np.array([]))
    common = np.sum(z/(1+n*t))/(25+np.sum(n/(1+n*t)))
    count,total = stats.get(team,(0.,0.))
    return (common+t*total)/(1+t*count)


def run(folder):
    history = [[],[]]
    report = {}
    for season,games,rows,digest,receipt in baseline_seasons(folder):
        variance = [prior_variance(g) for g in history]
        stats = [defaultdict(lambda:np.zeros(2)) for _ in range(2)]
        rating,anchor = Ratings(),Ratings()
        elo = {r["id"].split("|",1)[1]:r["forecasts"][2] for r in locked("inspected",games)}
        source = {r["id"]:r for r in rows}
        models,weeks,ids = [],[],[]
        for stamp,group in groupby(sorted(games,key=lambda g:g["date"]),key=lambda g:g["date"]):
            day = date.fromisoformat(stamp)
            standard,anchored,pending = [],[],[]
            for g in group:
                teams = g["team1"],g["team2"]
                key = "|".join([stamp,*teams])
                p,context = rating.issue(day,*teams,(-.53,.17))
                goals = g["score"]["ft"]
                y = 0 if goals[0]>goals[1] else 2 if goals[0]<goals[1] else 1
                standard.extend(rating.factors(context,y))
                if key not in source:
                    continue
                row = source[key]
                assert row["y"]==y
                base,rate = np.array(row["p"]),np.array(row["rates"])
                alt,context = anchor.issue(day,*teams,base_thresholds(base))
                anchored.extend(anchor.factors(context,y))
                predictions = []
                for t in ([0.,0.],variance):
                    delta = np.array([correction(s,team,var) for s,team,var in zip(stats,teams,t)])
                    predictions.append(vector(*np.clip(rate+np.sqrt(rate)*delta,.15,4)))
                league,club = predictions
                models.append([base,league,club,(club+base)/2,elo[key],p,(base+p)/2,alt])
                weeks.append(day.isocalendar()[:2])
                ids.append(key)
                pending.append((teams,(goals-rate)/np.sqrt(rate)))
            rating.release(day,standard)
            anchor.release(day,anchored)
            for teams,z in pending:
                for s,team,error in zip(stats,teams,z):
                    s[team] += [1,error]
        assert ids==[r["id"] for r in rows]
        p,y = np.array(models),np.array([r["y"] for r in rows])
        metrics = score_arrays(p,y,weeks,NAMES,FAMILY)
        assert abs(metrics[0]["loss"]-receipt["metrics"][0]["loss"])<1e-12
        loss = -np.log(p[np.arange(len(y)),:,y])
        contrasts = {}
        for b,c in PAIRS:
            delta = loss[:,b]-loss[:,c]
            hac = compare(delta,weeks) if np.max(abs(delta))>1e-12 else dict(mean_loss_advantage=0.,standard_error=0.,raw_two_sided_p=1.)
            contrasts[NAMES[c]+"_vs_"+NAMES[b]] = dict(gain_pct=100*(1-loss[:,c].sum()/loss[:,b].sum()),
                intervals_pct=blocks(p[:,[b,c]],y,weeks,FAMILY),hac=hac)
        report[season] = dict(fixture_sha256=digest,paired=len(rows),source=len(games),metrics=metrics,contrasts=contrasts,
            earlier_club_seasons=[len(h) for h in history],random_effect_variances=variance)
        for h,s in zip(history,stats):
            h.extend(s.values())
    holm([c["hac"] for r in report.values() for c in r["contrasts"].values()])
    return report


if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2))
