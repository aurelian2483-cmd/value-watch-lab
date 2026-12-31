"""Chronological NRL short-margin form, split at half-time on the same prior matches."""
import csv
import json
import sys
from collections import Counter,defaultdict
from pathlib import Path

import numpy as np
from scipy.special import expit,logit
from nov27_sports import nrl,rugby
from nov27_sensitivity import blocks
from replay import score_arrays


def run(path):
    base={}
    rugby(path,lambda day,h,a,y,p:base.update({(day,h,a):p}))
    games=nrl.load_matches(path)
    margins={}
    with path.open(encoding="utf-8-sig",newline="") as f:
        for r in csv.DictReader(f):
            if r["competition"] in ("NRL","NRL Premiership") and r["home_team_score"].isdecimal() and r["away_team_score"].isdecimal():
                key=(r["date"],r["home_team"],r["away_team"])
                if not nrl.START_YEAR<=int(r["date"][:4])<=nrl.LAST_TEST_YEAR:
                    continue
                assert key not in margins
                margins[key]=[r[k] for k in ("home_team_ht_score","away_team_ht_score","home_team_score","away_team_score")]
    history,years,excluded=defaultdict(list),defaultdict(list),Counter()
    names=["home_elo","full_margin","opening_half","closing_half"]
    for day,h,a,y in games:
        if (day,h,a) in base:
            benchmark=base[day,h,a]
            def form(team):
                recent=[v for d,v in history[team] if 2<=(day-d).days<=365][-6:]
                return np.sum(recent,axis=0)/(len(recent)+3) if recent else np.zeros(3)
            adjustment=.025*(form(h)-form(a))
            draw=benchmark[1]
            chance=expit(logit(benchmark[0]/(1-draw))+adjustment)
            probs=np.column_stack([(1-draw)*chance,np.full(3,draw),(1-draw)*(1-chance)])
            years[day.year].append((np.vstack([benchmark,probs]),y,day.isocalendar()[:2]))
        fh,fa,th,ta=margins[day.isoformat(),h,a]
        if not (fh.isdecimal() and fa.isdecimal() and int(fh)<=int(th) and int(fa)<=int(ta)):
            excluded[day.year]+=1
            continue
        full=int(th)-int(ta)
        first=int(fh)-int(fa)
        v=np.clip([full,2*first,2*(full-first)],-21,21)
        history[h].append((day,v))
        history[a].append((day,-v))
    out={}
    for season,obs in years.items():
        p,y,w=zip(*obs)
        p,y=np.array(p),np.array(y)
        metrics=score_arrays(p,y,w,names,15)
        out[season]=dict(n=len(y),metrics=metrics,contrasts={names[i]+" versus "+names[j]:
                    dict(gain_pct=100*(1-metrics[i]["loss"]/metrics[j]["loss"]),interval=blocks(p[:,[j,i]],y,w,15))
                    for i,j in [(1,0),(2,0),(3,0),(2,1),(3,1)]})
    return dict(excluded_updates=excluded,development=out)


if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2,allow_nan=False))
