"""Team surprise histories with fixed, causally masked attention and spaced lags."""
import json
import sys
from collections import defaultdict
from datetime import date
from itertools import groupby
from pathlib import Path
import numpy as np
from scipy.special import softmax
from scipy.stats import kruskal
from head_to_head import baseline_seasons
from margin_law import paired
from opponent_strength import blocks,score_arrays
from paired_hac import holm

NAMES=["source_recent_form","uniform_eight","strength_attention","dense_four","spaced_four","dilation_two"]
PAIRS=[(0,1),(0,2),(0,3),(0,4),(1,2),(3,4),(0,5),(3,5)]


def key(prob):
    angle=np.pi*prob
    return 2*np.array([np.cos(angle),np.sin(angle)])


def history_forecasts(past,q):
    k=np.stack([record[0] for record in past])
    v=np.array([record[1] for record in past])
    weights=softmax(k@q/np.sqrt(2))
    return np.array([v.mean(),weights@v,v[-4:].mean(),v[[-1,-2,-4,-8]].mean(),v[[-1,-3,-5,-7]].mean()])


def run(folder):
    existing=json.loads(Path(__file__).with_name("rate_bands_results.json").read_text())
    history=defaultdict(list)
    report={}
    for season,games,rows,digest,receipt in baseline_seasons(folder):
        models,weeks=[],[]
        adapted=0
        goals={"|".join([g["date"],g["team1"],g["team2"]]):np.subtract(*g["score"]["ft"]) for g in games}
        assert digest==existing[season]["fixture_sha256"]
        rows_by_day=groupby(rows,key=lambda r:r["id"][:10])
        margin_errors,total=[],[]
        for day,group in rows_by_day:
            updates=[]
            for row in group:
                _,h,a=row["id"].split("|")
                p=np.array(row["p"])
                expected=p[0]+.5*p[1]
                observed=1-row["y"]/2
                keys=[key(expected),key(1-expected)]
                prior=[history[h],history[a]]
                adjusted=np.tile(p,(5,1))
                if min(map(len,prior))>=8:
                    assert all(hist[-1][2]<day for hist in prior)
                    home,away=[history_forecasts(hist[-8:],q) for hist,q in zip(prior,keys)]
                    z=.5*(home-away)
                    adjusted=softmax(np.log(p)+np.outer(z,[1,0,-1]),axis=1)
                    adapted+=1
                models.append(np.vstack([p,adjusted]))
                weeks.append(date.fromisoformat(day).isocalendar()[:2])
                for team,q,e in [(h,keys[0],observed-expected),(a,keys[1],expected-observed)]:
                    updates.append((team,(q,e,day)))
                rh,ra=row["rates"]
                total.append(rh+ra)
                margin_errors.append((goals[row["id"]]-(rh-ra))/np.sqrt(rh+ra))
            for team,record in updates:
                history[team].append(record)
        p=np.stack(models)
        y=np.array([r["y"] for r in rows])
        metrics=score_arrays(p,y,weeks,NAMES,48)
        assert abs(metrics[0]["loss"]-receipt["metrics"][0]["loss"])<1e-12
        loss=-np.log(p[np.arange(len(y)),:,y])
        contrasts={NAMES[j]+"_vs_"+NAMES[i]:dict(hac=paired(loss[:,i]-loss[:,j],weeks),
                   intervals_pct=blocks(p[:,[i,j]],y,weeks,48)) for i,j in PAIRS}
        r=dict(fixture_sha256=digest,metrics=metrics,contrasts=contrasts,eligible=len(rows),
               both_teams_eight=adapted,fallback=len(rows)-adapted)
        cuts=existing[season]["diagnostics"].get("cuts")
        if cuts:
            bands=np.searchsorted(cuts,total)
            samples=[np.array(margin_errors)[bands==i] for i in range(3)]
            test=kruskal(*samples)
            r["signed_rank_groups"]=dict(prior_season_cuts=cuts,sizes=[len(g) for g in samples],
                medians=[np.median(g) for g in samples],statistic=test.statistic,raw_two_sided_p=test.pvalue)
        report[season]=r
    holm([c["hac"] for r in report.values() for c in r["contrasts"].values()])
    holm([r["signed_rank_groups"] for r in report.values() if "signed_rank_groups" in r])
    return report


if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2,allow_nan=False))
