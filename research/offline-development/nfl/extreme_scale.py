"""Explore a prior-block estimate of the NFL margin scale on inspected seasons."""
import json
import sys
from pathlib import Path

import numpy as np
from scipy.optimize import brentq
from scipy.special import ndtr, ndtri
from margin_distribution import audit
from block_extremes import distribution


def fit(z):
    # Each completed regular season has 256 games. Blocks reset at season boundaries.
    assert len(z)%256 == 0
    maxima = abs(z).reshape(-1,8).max(axis=1)
    base, gev, pars = distribution(maxima)
    def error(value):
        return .05*base.cdf(value)+.95*gev.cdf(value)-.9**8
    q = brentq(error, 0, 20)
    scale = q/ndtri(.95)
    def cdf(x):
        return ndtr(x/scale)
    return (cdf,cdf), dict(blocks=len(maxima),parameters=pars,implied_scale=scale)


if __name__=="__main__":
    names = ["home_elo","normal_margin","extreme_scale","half_pool"]
    print(json.dumps(audit(Path(sys.argv[1]), names=names, season_tail_fit=fit), indent=2,allow_nan=False))
