"""Evaluate lag controls and recurrent correctors on released sport-specific Elo residuals."""
import json
import sys
from collections import defaultdict,deque
from datetime import timedelta
from itertools import groupby
from pathlib import Path

import numpy as np
from scipy.special import expit,logit
from alarm_sports import run
from nov27_sensitivity import blocks
from tennis import replay as atp
from sequence_cells import fit_all,pack


def develop(rows,delay):
    history = defaultdict(list)
    pending,training = deque(),[]
    forecasts,audit = [],{}
    for season,group in groupby(rows,key=lambda r:r[1]):
        matches = list(group)
        start = matches[0][0]
        prior = [v for day,v in training if day+timedelta(days=delay)<=start]
        design,lengths = [],[]
        for day,cohort in groupby(matches,key=lambda r:r[0]):
            while pending and pending[0][0]+timedelta(days=delay)<=day:
                played,changes = pending.popleft()
                for team,v in changes.items():
                    history[team].append((played,v))
            totals,issued = defaultdict(lambda:np.zeros(2)),{}
            for _,_,a,b,y,p in cohort:
                for t in (a,b):
                    if t not in issued:
                        series = [v for past,v in history[t][-5:] if (day-past).days<=180]
                        issued[t] = pack(series,1)
                    x,l = issued[t]
                    design.append(x)
                    lengths.append(l)
                if y!=1:
                    decisive = p[0]/(1-p[1])
                    err = float(y==0)-decisive
                    var = decisive*(1-decisive)
                    totals[a] += err,var
                    totals[b] += -err,var
            changes = {}
            for t,(err,var) in totals.items():
                changes[t] = [err/np.sqrt(var)]
                training.append((day,(*issued[t],changes[t])))
            pending.append((day,changes))
        if prior and season>={42:2021,2:2017,1:2024}[delay]:
            train_x,train_l,train_y = map(np.asarray,zip(*prior))
            estimates,weights = fit_all(train_x,train_l,train_y,np.array(design),np.array(lengths))
            audit[season] = dict(prior_participant_dates=len(prior),weights=weights)
        else:
            estimates = np.zeros((3,len(design),1))
        for i,(day,s,a,b,y,p) in enumerate(matches):
            decisive = p[0]/(1-p[1])
            shift = (estimates[:,2*i,0]-estimates[:,2*i+1,0])/(2*np.sqrt(decisive*(1-decisive)))
            q = expit(logit(decisive)+np.clip(shift,-.75,.75))
            probs = np.column_stack([(1-p[1])*q,np.full(3,p[1]),(1-p[1])*(1-q)])
            base = np.array(p)
            forecasts.append((day,s,y,base,[*probs,(base+probs[1])/2,(base+probs[2])/2]))
    return forecasts,audit


def evaluate(folder):
    cache,result = {},{}
    for j,label in enumerate(["ridge","lstm","gru","half_lstm","half_gru"]):
        def predict(rows,delay):
            if delay not in cache:
                cache[delay] = develop(rows,delay)
            for day,s,y,p,models in cache[delay][0]:
                yield day,s,y,[p,models[j]],int(np.max(abs(p-models[j]))>1e-12)
        result[label] = run(folder,predict,label,7)
    direct = {}
    for delay,(rows,audit) in cache.items():
        annual = {}
        for year,group in groupby(rows,key=lambda r:r[1]):
            if year < {42:2021,2:2017,1:2024}[delay]:
                continue
            batch = list(group)
            family = 7*len(result["ridge"][{42:"atp",2:"nfl",1:"nrl"}[delay]])
            pairs = {}
            for j,name in [(1,"lstm"),(2,"gru")]:
                if delay==42:
                    sample = [(d,y==0,[m[0][0],m[j][0]]) for d,_,y,_,m in batch]
                    pairs[name] = atp.metrics(sample,year,["ridge",name],family)["models"][name]
                else:
                    y = np.array([r[2] for r in batch])
                    p = np.array([[r[4][0],r[4][j]] for r in batch])
                    w = [r[0].isocalendar()[:2] for r in batch]
                    loss = -np.log(p[np.arange(len(y)),:,y]).sum(axis=0)
                    pairs[name] = dict(gain_pct=100*(1-loss[1]/loss[0]),intervals_pct=blocks(p,y,w,family))
            annual[year] = pairs
        direct[{42:"atp",2:"nfl",1:"nrl"}[delay]] = annual
    return dict(development=result,versus_ridge=direct,training={k:v[1] for k,v in cache.items()})


if __name__=="__main__":
    print(json.dumps(evaluate(Path(sys.argv[1])),indent=2))
