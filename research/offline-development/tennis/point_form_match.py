"""Held-back tournament-start histories used to tilt global match Elo."""
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path
import numpy as np
from scipy.special import expit, logit

from replay import load, predict, metrics

HERE=Path(__file__).resolve().parent
NAMES=["global_elo","serve","return","both"]


def counts(row,side):
    fields=[row[side+"_"+k] for k in ("svpt","1stIn","1stWon","2ndWon")]
    if any(v=="" for v in fields):
        return None
    n,first,win1,win2=map(int,fields)
    if not (0<n and 0<=win1<=first<=n and 0<=win2<=n-first):
        return None
    return win1+win2,n


def prior(records,day):
    valid=[a for d,a in records if 42<=(day-d).days<=365]
    w,n,r,m=np.sum(valid,axis=0) if valid else (0,0,0,0)
    return np.array([(124+w)/(200+n),(76+r)/(200+m)])


def run(folder):
    games,_=load(folder)
    forecasts=predict(games)
    raw={}
    for file in json.loads((HERE/"sources.json").read_text()):
        with (folder/file).open(encoding="utf-8-sig",newline="") as stream:
            for row in csv.DictReader(stream):
                key=row["tourney_id"],row["match_num"]
                raw[key]=counts(row,"w"),counts(row,"l")
    history,observations,excluded=defaultdict(list),defaultdict(list),defaultdict(int)
    for day,key,surface,w,l in games:
        year=day.year
        if year in forecasts:
            stamp,target,p=forecasts[year][len(observations[year])]
            a,b=sorted([w,l])
            assert day==stamp and target==(w==a)
            ds,dr=prior(history[a],day)-prior(history[b],day)
            values=expit(logit(p[0])+2*np.array([0,ds,dr,ds+dr]))
            observations[year].append((day,target,values))
        winner,loser=raw[key]
        if winner is None or loser is None:
            excluded[year]+=1
            continue
        for player,(won,n),(opp,m) in [(w,winner,loser),(l,loser,winner)]:
            history[player].append((day,(won,n,m-opp,m)))
    ref=json.loads((HERE/"results.json").read_text())["development"]
    out={}
    for year,obs in observations.items():
        out[year]=metrics(obs,year,NAMES,12)
        assert len(obs)==ref[str(year)]["n"]
        assert abs(out[year]["models"]["global_elo"]["log_loss"]-ref[str(year)]["models"]["global_elo"]["log_loss"])<1e-12
    return dict(excluded_point_updates=excluded,development=out)


if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2,allow_nan=False))
