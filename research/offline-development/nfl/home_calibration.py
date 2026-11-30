"""Fit a home log-odds correction from earlier regular seasons only."""
import json
import sys
from itertools import groupby
from pathlib import Path
import numpy as np
from scipy.optimize import brentq
from scipy.special import expit
from replay_nfl import load, run, score_arrays
from nov27_sensitivity import blocks

def analyze(path):
    games,coverage = load(path)
    seasons = iter((year,list(group)) for year,group in groupby(games,key=lambda row:row[0]))
    history = {0:[],2:[]}
    results = {}
    def score(p,y,weeks,names,_):
        year,season = next(seasons)
        home = np.array([r[4]==0 for r in season])
        outcome = np.array([0 if r[5]>0 else 1 if r[5]==0 else 2 for r in season])
        np.testing.assert_array_equal(outcome,y)
        observed = home & (y!=1)
        if year>=2017:
            results[year] = {}
        for index,prior in history.items():
            reference = p[:,index]
            odds = np.log(reference[:,0]/reference[:,2])
            if year>=2017:
                earlier = np.concatenate(prior)
                def gradient(delta):
                    return np.sum(expit(earlier[:,0]+delta)-earlier[:,1]) + 16*delta
                adjustment = brentq(gradient,-5,5)
                win = expit(odds+home*adjustment)
                tie = reference[:,1]
                adjusted = np.column_stack([(1-tie)*win,tie,(1-tie)*(1-win)])
                np.testing.assert_allclose(adjusted[~home],reference[~home],rtol=0,atol=1e-12)
                pair = np.stack([reference,adjusted],axis=1)
                results[year][names[index]] = dict(earlier_decisive_home_games=len(earlier),
                    eligible=len(season),neutral=int((~home).sum()),log_odds_shift=adjustment,
                    metrics=score_arrays(pair,y,weeks,[names[index],"prior_home_shift"],8),
                    adjusted_intervals_pct=blocks(pair,y,weeks,8))
            prior.append(np.column_stack([odds[observed],y[observed]==0]))
    run(games,first_scored=2012,scorer=score)
    return dict(reconciliation=coverage,development=results)

if __name__=="__main__":
    print(json.dumps(analyze(Path(sys.argv[1])),indent=2))
