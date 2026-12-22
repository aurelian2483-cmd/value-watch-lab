"""Matched positive-time forecast quantiles for log and square-root transforms."""
import json
import sys
from pathlib import Path
import numpy as np
from scipy.special import ndtr, ndtri
from winning_duration import run

LEVELS = (np.arange(100)+.5)/100
PROBS = np.r_[LEVELS,.1,.5,.9]


def quantiles(sample):
    log = np.log(sample)
    root = np.sqrt(sample)
    # A Gaussian on square-root time is conditioned to be positive before inversion.
    left = ndtr(-root.mean()/root.std())
    a = np.exp(log.mean()+log.std()*ndtri(PROBS))
    b = (root.mean()+root.std()*ndtri(left+(1-left)*PROBS))**2
    return a,b


def score(sample,y):
    a,b = quantiles(sample)
    def grid_loss(q):
        e = y-q[:-3]
        return 2*np.mean(np.maximum(e*LEVELS,e*(LEVELS-1)))
    return [grid_loss(a),grid_loss(b),float(a[-3]<=y<=a[-1]),float(b[-3]<=y<=b[-1]),
            abs(a[-2]-y),abs(b[-2]-y)]


if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1]),score,("log_grid","sqrt_grid"),2),indent=2,allow_nan=False))
