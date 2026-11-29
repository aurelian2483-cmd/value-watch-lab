"""Four pre-specified development comparisons on six already inspected EPL seasons."""
import hashlib
import json
import subprocess
import sys
import tempfile
from datetime import date
from itertools import groupby
from pathlib import Path

import numpy as np
from scipy.optimize import minimize

from audit import BLOB, HERE, PIN, canonical, evaluate, verify_text
from nov27_sensitivity import blocks
from replay import score_arrays
from six_seasons import vector

MODELS = ["source_recent_form", "season_ridge", "decayed_ridge", "half_pool", "prior_loss_pool"]
COMPARISONS = 24

def fit(history, day, decay):
    """Each goal rate depends on venue, the scoring club and the opposing club."""
    teams = sorted({t for _,h,a,_,_ in history for t in (h,a)})
    lookup = {t:i for i,t in enumerate(teams)}
    n = len(teams)
    home = np.array([lookup[h] for _,h,_,_,_ in history])
    away = np.array([lookup[a] for _,_,a,_,_ in history])
    attack = np.concatenate([home,away])
    defence = np.concatenate([away,home])
    venue = np.repeat([0,1],len(history))
    goals = np.array([h for _,_,_,h,_ in history]+[a for _,_,_,_,a in history])
    age = np.array([day-d for d,*_ in history])
    assert age.min()>0
    weights = np.tile(np.exp2(-age/180) if decay else np.ones(len(age)),2)
    def objective(theta):
        team = theta[2:]
        eta = theta[venue]+team[attack]+team[n+defence]
        mean = np.exp(eta)
        residual = weights*(mean-goals)
        cost = weights@(mean-goals*eta)+4*(team@team)
        gradient = np.concatenate([np.bincount(venue,residual,minlength=2),
                                   np.bincount(attack,residual,minlength=n)+8*team[:n],
                                   np.bincount(defence,residual,minlength=n)+8*team[n:]])
        return cost,gradient
    result = minimize(objective,np.zeros(2+2*n),jac=True,method="L-BFGS-B",
                      bounds=[(-3,3)]*2+[(-2,2)]*(2*n),
                      options={"ftol":1e-12,"gtol":1e-7,"maxiter":160})
    if not result.success:
        raise ValueError(result.message)
    theta=result.x
    return theta[:2],dict(zip(teams,theta[2:2+n])),dict(zip(teams,theta[2+n:]))

def probability(params, home, away):
    intercept,attack,concede=params
    rates=np.exp(intercept+[attack.get(home,0)+concede.get(away,0),
                             attack.get(away,0)+concede.get(home,0)])
    return vector(*np.clip(rates,.15,4))

def load_season(folder, season):
    path=folder/(season+".json")
    data=path.read_bytes()
    assert hashlib.sha256(data).hexdigest()==json.loads((HERE/"pins.json").read_text())[path.name]
    fixtures=json.loads(data)["matches"]
    if season=="2025-26":
        expected=verify_text((folder/"england.txt").read_bytes())
        for g in fixtures:
            ft=g["score"] if isinstance(g["score"],list) else g["score"]["ft"]
            assert expected.pop((g["date"],canonical(g["team1"]),canonical(g["team2"])))==ft
            g["score"]={"ft":ft}
        assert not expected
    pairs={(g["team1"],g["team2"]) for g in fixtures}
    assert len(fixtures)==len(pairs)==380 and all((a,h) in pairs and h!=a for h,a in pairs)
    return fixtures

def forecast(fixtures, reference, previous):
    current, rows = [], []
    log_weight=np.zeros(2)
    for day, cohort in groupby(sorted(fixtures,key=lambda r:r["date"]),key=lambda r:r["date"]):
        today=date.fromisoformat(day).toordinal()
        batch=list(cohort)
        eligible=[g for g in batch if "|".join([day,g["team1"],g["team2"]]) in reference]
        if eligible:
            local=fit(current,today,False)
            rolling=fit([g for g in previous+current if today-g[0]<=730],today,True)
            weights=np.exp(log_weight-log_weight.max())
            weights/=weights.sum()
            loss=np.zeros(2)
            for game in eligible:
                h,a=game["team1"],game["team2"]
                key="|".join([day,h,a])
                base=np.array(reference[key]["p"])
                decayed=probability(rolling,h,a)
                forecasts=[base,probability(local,h,a),decayed,(base+decayed)/2,
                           weights[0]*base+weights[1]*decayed]
                y=reference[key]["y"]
                loss-=np.log([base[y],decayed[y]])
                rows.append((key,forecasts,y))
            log_weight-=.25*loss
        current.extend((today,g["team1"],g["team2"],*g["score"]["ft"]) for g in batch)
    assert len(rows)==len(reference) and {r[0] for r in rows}==set(reference)
    return current,rows

def run(folder):
    prior=[]
    report={}
    source=subprocess.check_output(["git","-C",HERE,"show",PIN+":scripts/match_intelligence_backtest.cjs"])
    assert hashlib.sha1(b"blob "+str(len(source)).encode()+b"\0"+source).hexdigest()==BLOB
    with tempfile.TemporaryDirectory() as tmp:
        core=Path(tmp)/"source.cjs"
        core.write_bytes(source)
        for year in range(2020,2026):
            season=f"{year}-{str(year+1)[2:]}"
            fixtures=load_season(folder,season)
            baseline=evaluate(fixtures,core)
            reference={r["id"]:r for r in baseline}
            assert len(baseline)==len(reference)
            updated,rows=forecast(fixtures,reference,prior)
            prior.extend(updated)
            p=np.array([r[1] for r in rows])
            y=np.array([r[2] for r in rows])
            assert np.isfinite(p).all() and (p>0).all() and np.allclose(p.sum(axis=2),1)
            weeks=[date.fromisoformat(r[0][:10]).isocalendar()[:2] for r in rows]
            report[season]=dict(n=len(rows),covered_source_rows=len(fixtures),
                metrics=score_arrays(p,y,weeks,MODELS,COMPARISONS),
                paired_blocks_pct={name:blocks(p[:,[0,i]],y,weeks,COMPARISONS)
                                   for i,name in enumerate(MODELS) if i},
                fixture_sha256=hashlib.sha256("\n".join(r[0] for r in rows).encode()).hexdigest())
    return report

if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2))
