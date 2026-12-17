"""Inverse Gaussian winning times with identical earlier contexts and race masks."""
import json
import sys
from pathlib import Path
import numpy as np
from scipy.special import ndtr, log_ndtr
from scipy.stats import invgauss
from winning_duration import run, score

NODES, WEIGHTS = np.polynomial.legendre.leggauss(80)


def inverse_score(sample,y):
    x = np.asarray(sample)
    mean = x.mean()
    # MLE of inverse shape, expressed without subtracting nearly equal reciprocals.
    inv_shape = np.mean((x-mean)**2/x)/mean**2
    shape = 1/inv_shape
    sd = np.sqrt(mean**3*inv_shape)
    def cdf(t):
        k = np.sqrt(shape/t)
        return ndtr(k*(t/mean-1))+np.exp(2*shape/mean+log_ndtr(-k*(t/mean+1)))
    high = max(y, mean+20*sd)
    low = max(0,min(y,mean-20*sd))
    assert (low==0 or cdf(low)<1e-12) and 1-cdf(high)<1e-12
    def integral(a,b,upper):
        half = (b-a)/2
        f = cdf((b+a)/2+half*NODES)
        return half*(WEIGHTS@((1-f if upper else f)**2))
    crps = integral(low,y,False)+integral(y,high,True)
    law = invgauss(mean/shape,scale=shape)
    return crps,float(.1<=cdf(y)<=.9),abs(y-law.median())


def replay(path,control):
    def compare(sample,y):
        old = score(sample,y)
        c,covered,error = inverse_score(sample,y)
        j = int(control=="lognormal")
        return [old[j],c,old[j+2],covered,old[j+4],error]
    return run(path,compare,(control,"inverse_gaussian"),4)


if __name__=="__main__":
    print(json.dumps({c:replay(Path(sys.argv[1]),c) for c in ("empirical","lognormal")},indent=2))
