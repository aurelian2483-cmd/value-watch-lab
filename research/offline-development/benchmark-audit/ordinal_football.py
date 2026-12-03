"""Season-frozen cumulative links on the December 2 ridge rating and common fixtures."""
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
from scipy.stats import laplace, logistic, norm
from colley_football import distribution, fit
from opponent_strength import BLOB, HERE, PIN, blocks, evaluate, load_season, score_arrays
from massey import Margins, gap
from paired_hac import compare, holm

LINKS = {"logistic":logistic,"probit":norm,"laplace":laplace}
NAMES = ["recent_form","ridge_softmax",*LINKS,"logistic_pool"]
FAMILY = 42

def prior(law):
    # Same initial probabilities at a zero team difference, irrespective of link.
    home,draw,away = distribution(0, np.array([.35,4.,np.log(.70)]))
    low,high = law.ppf([away,away+draw])
    scale = 1/(4*law.pdf(0))
    return np.array([(high+low)/2,np.log((high-low)/2),np.log(.65*scale)])

def probabilities(x,theta,law):
    location = np.exp(theta[2])*np.asarray(x)
    lo = theta[0]-np.exp(theta[1])-location
    hi = theta[0]+np.exp(theta[1])-location
    away,home = law.cdf(lo),law.sf(hi)
    draw = np.where(lo>=0,law.sf(lo)-law.sf(hi),law.cdf(hi)-away)
    return np.stack([home,draw,away],axis=-1)

def train(x,y,law):
    start = prior(law)
    if not len(x):
        return start
    def objective(theta):
        p = probabilities(x,theta,law)
        return -np.log(np.maximum(p[np.arange(len(x)),y],1e-300)).sum()+.5*np.square((theta-start)/[.35,.4,.5]).sum()
    result = minimize(objective,start,method="L-BFGS-B",bounds=[(-2,2),(-3,1),(-3,1.4)])
    if not result.success:
        raise ArithmeticError(result.message)
    return result.x

def run(folder):
    ref = json.loads((HERE/"massey_football_results.json").read_text())
    graph,x_history,y_history,report = Margins(),[],[],{}
    source = subprocess.check_output(["git","-C",HERE,"show",PIN+":scripts/match_intelligence_backtest.cjs"])
    assert hashlib.sha1(b"blob "+str(len(source)).encode()+b"\0"+source).hexdigest()==BLOB
    with tempfile.TemporaryDirectory() as tmp:
        core = Path(tmp)/"source.cjs"
        core.write_bytes(source)
        for season,receipt in ref.items():
            fixtures = load_season(folder,season)
            benchmark = evaluate(fixtures,core)
            ids = [r["id"] for r in benchmark]
            eligible = set(ids)
            digest = hashlib.sha256("\n".join(ids).encode()).hexdigest()
            assert digest==receipt["fixture_sha256"] and len(ids)==len(eligible)==receipt["paired"]
            coefficients = {name:train(np.array(x_history),np.array(y_history,dtype=int),law) for name,law in LINKS.items()}
            soft = fit(list(zip(np.asarray(x_history)/4,y_history)))
            features = {}
            for ds,group in groupby(sorted(fixtures,key=lambda r:r["date"]),key=lambda r:r["date"]):
                batch,day = list(group),date.fromisoformat(ds)
                ratings = graph.solve(day,6)
                for g in batch:
                    h,a = g["team1"],g["team2"]
                    key = "|".join((ds,h,a))
                    if key in eligible:
                        features[key] = gap(ratings,h,a)
                for g in batch:
                    h,a = g["score"]["ft"]
                    graph.add(day,g["team1"],g["team2"],h-a)
            assert set(features)==eligible and all(d is not None for d in features.values())
            x = np.array([features[key] for key in ids])
            y = np.array([r["y"] for r in benchmark])
            base = np.array([r["p"] for r in benchmark])
            ordinal = [probabilities(x,coefficients[n],law) for n,law in LINKS.items()]
            p = np.stack([base,distribution(x/4,soft),*ordinal,(base+ordinal[0])/2],axis=1)
            assert np.all(p>0) and np.allclose(p.sum(axis=2),1.,rtol=0,atol=1e-12)
            weeks = [date.fromisoformat(key[:10]).isocalendar()[:2] for key in ids]
            metrics = score_arrays(p,y,weeks,NAMES,FAMILY)
            assert abs(metrics[1]["loss"]-receipt["metrics"][3]["loss"])<1e-10
            assert abs(metrics[0]["loss"]-receipt["metrics"][0]["loss"])<1e-12
            loss = -np.log(p[np.arange(len(y)),:,y])
            contrasts = {}
            for k,j in [(0,j) for j in (2,3,4,5)]+[(1,j) for j in (2,3,4)]:
                contrasts[NAMES[j]+"_vs_"+NAMES[k]]=dict(gain_pct=100*(1-loss[:,j].sum()/loss[:,k].sum()),
                    intervals_pct=blocks(p[:,[k,j]],y,weeks,FAMILY),hac=compare(loss[:,k]-loss[:,j],weeks))
            report[season] = dict(paired=len(ids),source=len(fixtures),fixture_sha256=digest,training_n=len(x_history),
                coefficients={n:c.tolist() for n,c in coefficients.items()},metrics=metrics,contrasts=contrasts)
            x_history.extend(x)
            y_history.extend(y)
    records = [c["hac"] for r in report.values() for c in r["contrasts"].values()]
    assert len(records)==FAMILY
    holm(records)
    return report

if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2))
