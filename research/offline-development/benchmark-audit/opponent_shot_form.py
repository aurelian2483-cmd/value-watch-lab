"""Opponent strength measured before each earlier shot observation. Development only."""
import hashlib
import json
import subprocess
import sys
import tempfile
from collections import defaultdict
from datetime import date
from pathlib import Path

import numpy as np
from scipy.special import softmax

from fitted_shot_history import (
    BLOB, HERE, PIN, OUTCOME, blocks, compare, features, fit, forecast, holm,
    label, matched_seasons, score_arrays,
)

NAMES = ["source", "blend", "total_shots", "schedule_only", "equal_adjustment", "fitted_adjustment"]
PAIRS = [(i,j) for i in (3,4,5) for j in (0,1,2)] + [(5,4)]
FAMILY = 5 * len(PAIRS)


def design(values, name):
    if name == "total_shots":
        return values[:, :1]
    if name == "schedule_only":
        return values[:, 1:]
    if name == "equal_adjustment":
        return values.sum(axis=1, keepdims=True)
    return values


def steffensen(x, base, y):
    """Fixed point of a bounded scalar ridge gradient step, accelerated by delta squared."""
    x = x.ravel()
    step = 1 / (.1 + np.mean(x*x))
    def grad(b):
        q = softmax(np.log(base) + np.outer(x*b, OUTCOME),axis=1)
        return np.mean(x*(q@OUTCOME-OUTCOME[y]))+.1*b
    b = 0.
    fallbacks = 0
    for count in range(1,101):
        residual = grad(b)
        if abs(residual) <= 1e-10:
            return b, dict(iterations=count, gradient=abs(residual), fallbacks=fallbacks)
        first = b-step*residual
        second = first-step*grad(first)
        denom = (second-first)-(first-b)
        if abs(denom) <= np.finfo(float).eps * max(1.,abs(b)):
            b = first
            fallbacks += 1
        else:
            trial = b-(first-b)**2/denom
            if abs(grad(trial)) < abs(residual):
                b = trial
            else:
                b = first
                fallbacks += 1
    raise RuntimeError("Steffensen iteration limit")


def run(folder, core, observe=None):
    previous=json.loads((HERE/"fitted_shot_results.json").read_text())
    history,training,report=defaultdict(list),[],{}
    for season,games,stats,elo,rows,digest,receipt in matched_seasons(folder,core):
        observations,invalid=[],[]
        for game in sorted(games,key=lambda g:g["date"]):
            stamp,h,a=game["date"],game["team1"],game["team2"]
            day=date.fromisoformat(stamp)
            key="|".join([stamp,h,a])
            home=features(history[h],day)
            away=features(history[a],day)
            if key in rows:
                base=np.asarray(rows[key]["p"])
                observations.append((base,(base+elo[key])/2,home-away,rows[key]["y"],day.isocalendar()[:2]))
            rec=stats.pop((day,label(h),label(a)))
            assert [int(rec[k]) for k in ("FTHG","FTAG")]==game["score"]["ft"]
            hs,vis,hst,ast=(int(rec[k]) for k in ("HS","AS","HST","AST"))
            if not (0<=hst<=hs and 0<=ast<=vis):
                invalid.append(key)
                continue
            # Freeze the opponent's pre-match raw form at the earlier match date.
            # Positive opponent net shots indicate a stronger previous schedule.
            history[h].append((day,np.array([hs-vis,away[0]])))
            history[a].append((day,np.array([vis-hs,home[0]])))
        assert not stats
        base,blend,values,y,weeks=zip(*observations)
        base,blend,values,y=map(np.asarray,(base,blend,values,y))
        predictions,records=[base,blend],{}
        for name in NAMES[2:]:
            if not training:
                predictions.append(blend)
                continue
            past,raw,labels=(np.concatenate(parts) for parts in zip(*training))
            xt=design(raw,name)
            center,scale=xt.mean(axis=0),xt.std(axis=0)
            assert np.all(scale>0)
            x=(xt-center)/scale
            test=(design(values,name)-center)/scale
            beta,detail=fit(past,x,labels,0.,False)
            pred=forecast(blend,test,beta)
            records[name]=dict(beta=beta.tolist(),center=center.tolist(),scale=scale.tolist(),reference=detail)
            if x.shape[1]==1:
                estimate,check=steffensen(x,past,labels)
                check["max_probability_error"]=float(np.max(abs(pred-forecast(blend,test,np.array([estimate])))))
                assert check["max_probability_error"]<=1e-8
                records[name]["steffensen"]=check
            predictions.append(pred)
        p=np.stack(predictions,axis=1)
        metrics=score_arrays(p,y,weeks,NAMES,FAMILY)
        ref=previous[season]
        assert digest==ref["fixture_sha256"] and len(y)==ref["n"] and invalid==ref["excluded_shot_updates"]
        for idx,old in [(0,0),(1,1),(2,3)]:
            for key in ("loss","brier","top_label_ece"):
                assert abs(metrics[idx][key]-ref["metrics"][old][key])<1e-12
        if observe is not None:
            observe(season,digest,p,y,weeks)
        contrasts={}
        if training:
            loss=-np.log(p[np.arange(len(y)),:,y])
            for i,j in PAIRS:
                contrasts[NAMES[i]+" versus "+NAMES[j]]=dict(
                    gain_pct=100*(1-loss[:,i].sum()/loss[:,j].sum()),
                    paired_intervals_pct=blocks(p[:,[j,i]],y,weeks,FAMILY),
                    hac=compare(loss[:,j]-loss[:,i],weeks))
        report[season]=dict(n=len(y),fixture_sha256=digest,training=sum(len(v[2]) for v in training),
                            invalid_shot_rows=invalid,metrics=metrics,fits=records,contrasts=contrasts)
        training.append((blend,values,y))
    tests=[c["hac"] for r in report.values() for c in r["contrasts"].values()]
    prior=json.loads((HERE/"search_20261226.json").read_text())
    windows=json.loads((HERE/"shot_window_results.json").read_text())
    prior.extend(c["weekly_hac"] for r in windows.values() for c in r["contrasts"].values())
    prior.extend(c["hac"] for r in previous.values() for c in r["contrasts"].values())
    assert len(prior)==1735 and len(tests)==FAMILY
    holm(tests)
    combined=prior+[dict(t) for t in tests]
    holm(combined)
    for t,c in zip(tests,combined[len(prior):]):
        t["recoverable_family_holm_p"]=c["holm_p"]
    return report


if __name__=="__main__":
    source=subprocess.check_output(["git","-C",HERE,"show",PIN+":scripts/match_intelligence_backtest.cjs"])
    assert hashlib.sha1(b"blob "+str(len(source)).encode()+b"\0"+source).hexdigest()==BLOB
    with tempfile.TemporaryDirectory() as tmp:
        core=Path(tmp)/"benchmark.cjs"
        core.write_bytes(source)
        print(json.dumps(run(Path(sys.argv[1]),core),indent=2,allow_nan=False))
