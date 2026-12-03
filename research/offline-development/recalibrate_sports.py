"""Freeze calibrators before each scored ATP or NFL season."""
import json
import sys
from collections import defaultdict
from datetime import timedelta
from itertools import groupby
from pathlib import Path

import numpy as np
from binary_recalibration import calibrate
from tennis import replay as tennis
from nfl import replay_nfl as nfl
from nov27_sensitivity import blocks
from replay import score_arrays
from nov27_sports import rugby

def atp(folder):
    rows,_ = tennis.load(folder)
    seasons = tennis.predict(rows,first_scored=2018)
    result,previous = {},[]
    for year,cohort in seasons.items():
        if year>=2021:
            first = cohort[0][0]
            training = [r for r in previous if r[0]+timedelta(days=42)<=first]
            base = np.array([r[2][0] for r in cohort])
            sigmoid,iso,params = calibrate([r[2][0] for r in training],[r[1] for r in training],base,True)
            sample = [(day,y,[b,s,i,(b+i)/2]) for (day,y,_),b,s,i in zip(cohort,base,sigmoid,iso)]
            result[year] = dict(fit=params,**tennis.metrics(sample,year,["match_elo","platt","isotonic","half_isotonic"],12))
        previous.extend(cohort)
    return result

def team_report(base,y,weeks,train,family):
    tie = base[:,1]
    home = base[:,0]/(1-tie)
    sigmoid,iso,params = calibrate([r[1] for r in train],[r[2] for r in train],home)
    def vector(h):return np.column_stack([(1-tie)*h,tie,(1-tie)*(1-h)])
    models = np.stack([base,vector(sigmoid),vector(iso),vector((iso+home)/2)],axis=1)
    names = ["home_elo","platt","isotonic","half_isotonic"]
    return dict(fit=params,metrics=score_arrays(models,y,weeks,names,family),
        intervals_pct={n:blocks(models[:,[0,i]],y,weeks,family) for i,n in enumerate(names) if i})

def rugby_nrl(path):
    cohorts = defaultdict(list)
    rugby(path,lambda day,h,a,y,p:cohorts[day.year].append((day,y,p)))
    previous,report = [],{}
    for year,cohort in cohorts.items():
        if previous:
            base = np.array([r[2] for r in cohort])
            y = np.array([r[1] for r in cohort])
            assert max(r[0] for r in previous)<cohort[0][0]
            report[year] = team_report(base,y,[r[0].isocalendar()[:2] for r in cohort],previous,6)
        previous.extend((day,p[0]/(1-p[1]),label==0) for day,label,p in cohort if label!=1)
    return report

def football_nfl(path):
    games,_ = nfl.load(path)
    years = iter((yr,list(g)) for yr,g in groupby(games,key=lambda r:r[0]))
    previous,report = [],{}
    def score(p,y,weeks,names,_):
        year,cohort = next(years)
        np.testing.assert_array_equal(y,[1-int(np.sign(r[5])) for r in cohort])
        base = p[:,0]
        tie = base[:,1]
        home = base[:,0]/(1-tie)
        if year>=2017:
            train = [r for r in previous if r[0]+timedelta(days=2)<=cohort[0][1]]
            report[year] = team_report(base,y,weeks,train,12)
        previous.extend((r[1],b,label==0) for r,b,label in zip(cohort,home,y) if label!=1)
    nfl.run(games,first_scored=2012,scorer=score)
    return report

if __name__=="__main__":
    folder = Path(sys.argv[1])
    print(json.dumps(dict(tennis=atp(folder/"tennis"),nfl=football_nfl(folder/"nfl.csv"),nrl=rugby_nrl(folder/"nrl.csv")),indent=2))
