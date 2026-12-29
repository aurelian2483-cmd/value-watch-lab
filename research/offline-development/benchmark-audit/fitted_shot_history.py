"""Walk-forward fitted shot contrasts on the six previously inspected EPL seasons."""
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

from shot_window_replay import (
    BLOB, HERE, PIN, blocks, compare, holm, label, matched_seasons, score_arrays,
)

OUTCOME = np.array([1., 0., -1.])
NAMES = ["source", "blend", "on_target", "all_shots", "joint", "sparse_joint"]
MODELS = [(slice(0,1), 0.), (slice(1,2), 0.), (slice(None), 0.), (slice(None), .02)]
# Add two component contrasts after inspecting the first 45 comparisons.
COMPARISONS = 55


def features(records, day):
    recent = [pair for stamp,pair in records if 3 <= (day-stamp).days <= 365][-8:]
    return np.sum(recent,axis=0)/(3+len(recent)) if recent else np.zeros(2)


def forecast(blend, x, beta):
    return softmax(np.log(blend)+(x@beta)[:,None]*OUTCOME,axis=1)


def fit(blend, x, y, penalty, accelerated):
    # Var(outcome | predictors) <= 1 gives a global gradient Lipschitz bound.
    ridge = .1
    bound = np.linalg.norm(x,2)**2/len(y)+ridge
    beta = np.zeros(x.shape[1])
    point, t = beta.copy(), 1.
    def update(b):
        gradient = x.T@(forecast(blend,x,b)@OUTCOME-OUTCOME[y])/len(y)+ridge*b
        trial = b-gradient/bound
        return np.sign(trial)*np.maximum(np.abs(trial)-penalty/bound,0.)
    for iteration in range(1,5001):
        new = update(point)
        residual = bound*np.max(np.abs(update(new)-new))
        if residual <= 1e-10:
            return new, dict(iterations=iteration,stationarity=float(residual))
        new_t = (1+np.sqrt(1+4*t*t))/2 if accelerated else 1.
        point = new+(t-1)/new_t*(new-beta)
        beta,t = new,new_t
    raise RuntimeError("Iteration limit")


def run(folder, core):
    history, training, result = defaultdict(list), [], {}
    for season,games,stats,elo,rows,digest,receipt in matched_seasons(folder,core):
        observations,invalid = [],[]
        for game in sorted(games,key=lambda g:g["date"]):
            stamp,h,a = game["date"],game["team1"],game["team2"]
            day = date.fromisoformat(stamp)
            key = "|".join([stamp,h,a])
            if key in rows:
                baseline = np.array(rows[key]["p"])
                blend = (baseline+elo[key])/2
                x = features(history[h],day)-features(history[a],day)
                observations.append((baseline,blend,x,rows[key]["y"],day.isocalendar()[:2]))
            r = stats.pop((day,label(h),label(a)))
            assert [int(r[k]) for k in ("FTHG","FTAG")] == game["score"]["ft"]
            hs,ass,hst,ast = (int(r[k]) for k in ("HS","AS","HST","AST"))
            if 0 <= hst <= hs and 0 <= ast <= ass:
                pair = np.array([hst-ast,hs-ass],dtype=float)
                history[h].append((day,pair))
                history[a].append((day,-pair))
            else:
                invalid.append(key)
        assert not stats
        b,m,x,y,weeks = zip(*observations)
        b,m,x,y = map(np.asarray,(b,m,x,y))
        predictions, fits, contrasts = [b,m],{},{}
        for name,(cols,penalty) in zip(NAMES[2:],MODELS):
            if training:
                old_m,old_x,old_y = (np.concatenate(v) for v in zip(*training))
                center,scale = old_x[:,cols].mean(axis=0),old_x[:,cols].std(axis=0)
                assert (scale>0).all()
                design, test = (old_x[:,cols]-center)/scale,(x[:,cols]-center)/scale
                beta,info = fit(old_m,design,old_y,penalty,False)
                fast,fast_info = fit(old_m,design,old_y,penalty,True)
                p = forecast(m,test,beta)
                err = abs(p-forecast(m,test,fast)).max()
                assert err < 1e-8
                predictions.append(p)
                fits[name] = dict(beta=beta.tolist(),center=center.tolist(),scale=scale.tolist(),
                                  ista=info,fista=fast_info,max_probability_difference=err)
            else:
                predictions.append(m)
        p = np.stack(predictions,axis=1)
        assert np.all(p>0) and np.allclose(p.sum(axis=2),1)
        metrics = score_arrays(p,y,weeks,NAMES,COMPARISONS)
        assert abs(metrics[0]["loss"]-receipt["metrics"][0]["loss"])<1e-12
        if training:
            losses = -np.log(p[np.arange(len(y)),:,y])
            for i,j in [(i,j) for i in range(2,6) for j in (0,1)]+[(5,4),(4,3),(3,2)]:
                delta = losses[:,j]-losses[:,i]
                hac = compare(delta,weeks) if np.any(delta) else dict(raw_two_sided_p=1.,mean_loss_advantage=0.,standard_error=0.)
                contrasts[NAMES[i]+" versus "+NAMES[j]]=dict(
                    gain_pct=100*(1-losses[:,i].sum()/losses[:,j].sum()),
                    paired_intervals_pct=blocks(p[:,[j,i]],y,weeks,COMPARISONS),hac=hac)
        result[season]=dict(n=len(y),training=sum(len(v[2]) for v in training),
                            fixture_sha256=digest,excluded_shot_updates=invalid,
                            fits=fits,metrics=metrics,contrasts=contrasts)
        training.append((m,x,y))
    tests=[c["hac"] for r in result.values() for c in r["contrasts"].values()]
    prior=json.loads((HERE/"search_20261226.json").read_text())
    prior_windows=json.loads((HERE/"shot_window_results.json").read_text())
    prior += [c["weekly_hac"] for r in prior_windows.values() for c in r["contrasts"].values()]
    assert len(prior)==1680 and len(tests)==COMPARISONS
    holm(tests)
    combined = prior+[dict(t) for t in tests]
    holm(combined)
    for t,c in zip(tests,combined[len(prior):]):
        t["recoverable_family_holm_p"]=c["holm_p"]
    return result


if __name__=="__main__":
    source=subprocess.check_output(["git","-C",HERE,"show",PIN+":scripts/match_intelligence_backtest.cjs"])
    assert hashlib.sha1(b"blob "+str(len(source)).encode()+b"\0"+source).hexdigest()==BLOB
    with tempfile.TemporaryDirectory() as tmp:
        core=Path(tmp)/"benchmark.cjs"
        core.write_bytes(source)
        print(json.dumps(run(Path(sys.argv[1]),core),indent=2,allow_nan=False))
