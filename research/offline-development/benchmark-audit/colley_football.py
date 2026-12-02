"""EPL development replay, fixed and prior-season calibrated Colley and equal pools."""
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
from scipy.special import softmax
from opponent_strength import BLOB, HERE, PIN, blocks, evaluate, forecast, load_season, score_arrays
from colley import Colley, difference

PRIOR = np.array([.35,4.,np.log(.70)])
NAMES = ["source_recent_form","colley","fitted_colley","half_colley","half_fitted_colley","colley_attack_defence_pool"]

def distribution(x, theta):
    z = theta[0]+theta[1]*np.asarray(x)
    return softmax(np.stack([z/2,np.full_like(z,theta[2]),-z/2],axis=-1),axis=-1)

def fit(history):
    if not history:
        return PRIOR.copy()
    x,y = zip(*history)
    def objective(theta):
        p = distribution(x,theta)
        return -np.log(p[np.arange(len(y)),y]).sum()+.5*np.sum(((theta-PRIOR)/[.35,2.,.35])**2)
    result = minimize(objective,PRIOR,method="L-BFGS-B",bounds=[(-2,2),(0,12),(-3,2)])
    if not result.success:
        raise ValueError(result.message)
    return result.x

def run(folder, observe=None):
    graph,history,results = Colley(),[],{}
    previous_goals = []
    checked = json.loads((HERE/"opponent_strength_results.json").read_text())
    source = subprocess.check_output(["git","-C",HERE,"show",PIN+":scripts/match_intelligence_backtest.cjs"])
    assert hashlib.sha1(b"blob "+str(len(source)).encode()+b"\0"+source).hexdigest()==BLOB
    with tempfile.TemporaryDirectory() as tmp:
        core = Path(tmp)/"source.cjs"
        core.write_bytes(source)
        for season,receipt in checked.items():
            fixtures = load_season(folder,season)
            benchmark = {r["id"]:r for r in evaluate(fixtures,core)}
            new_goals,goal_rows = forecast(fixtures,benchmark,previous_goals)
            previous_goals.extend(new_goals)
            attack_defence = {key:probs[2] for key,probs,_ in goal_rows}
            theta = fit(history)
            keys,forecasts,labels,weeks = [],[],[],[]
            train_n = len(history)
            for day,cohort in groupby(sorted(fixtures,key=lambda r:r["date"]),key=lambda r:r["date"]):
                batch = list(cohort)
                played = date.fromisoformat(day)
                ratings = graph.ratings(played)
                for game in batch:
                    h,a = game["team1"],game["team2"]
                    key = "|".join([day,h,a])
                    if key in benchmark:
                        row = benchmark[key]
                        x = difference(ratings,h,a)
                        fixed,fitted = distribution(x,PRIOR),distribution(x,theta)
                        base = np.asarray(row["p"])
                        forecasts.append([base,fixed,fitted,(base+fixed)/2,(base+fitted)/2,
                                          (attack_defence[key]+fitted)/2])
                        keys.append(key)
                        labels.append(row["y"])
                        weeks.append(played.isocalendar()[:2])
                        history.append((x,row["y"]))
                for game in batch:
                    h,a = game["score"]["ft"]
                    graph.record(played,game["team1"],game["team2"],(h>a)-(h<a))
            digest = hashlib.sha256("\n".join(keys).encode()).hexdigest()
            assert digest==receipt["fixture_sha256"] and len(keys)==len(benchmark)==receipt["n"]
            p,y = np.array(forecasts),np.array(labels)
            assert (p>0).all() and np.allclose(p.sum(axis=2),1.)
            scores = score_arrays(p,y,weeks,NAMES,30)
            assert abs(scores[0]["loss"]-receipt["metrics"][0]["loss"])<1e-12
            results[season] = dict(fixture_sha256=digest,paired=len(keys),source=len(fixtures),prior_n=train_n,
                coefficients=theta.tolist(),metrics=scores,paired_blocks_pct={
                    name:blocks(p[:,[0,i]],y,weeks,30) for i,name in enumerate(NAMES) if i})
            if observe is not None:
                observe(season,fixtures,keys,p,y,weeks)
    return results

if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2))
