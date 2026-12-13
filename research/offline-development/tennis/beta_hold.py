"""Integrate the advantage-game hold law under exchangeable service points within a game."""
import json
import sys
from pathlib import Path

import numpy as np
from scipy.special import roots_jacobi
from serve_game import HERE,hold,run


def expected_hold(p,k,n=12):
    # An iid Bernoulli sequence conditional on this game's latent p gives
    # beta-binomial counts over any fixed number of points.
    nodes,w = roots_jacobi(n,k*(1-p)-1,k*p-1)
    return w@hold((nodes+1)/2)/w.sum()


def evaluate(folder):
    alternatives = {f"beta_hold_{k}":(lambda p,k=k:expected_hold(p,k)) for k in (20,100)}
    report = run(folder,alternatives)
    original = json.loads((HERE/"serve_game_results.json").read_text())
    for year,r in report["development"].items():
        for key,v in original["development"][str(year)]["models"].items():
            assert abs(r["models"][key]["log_loss"]-v["log_loss"])<1e-12
    report["max_quadrature_change_on_grid"] = max(abs(expected_hold(p,k)-expected_hold(p,k,24))
        for p in np.linspace(.05,.95,91) for k in (20,100))
    return report


if __name__=="__main__":
    print(json.dumps(evaluate(Path(sys.argv[1])),indent=2))
