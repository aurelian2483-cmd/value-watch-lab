"""Evaluate a Gaussian race time plus a nonnegative exponential delay."""
import json
import sys
from pathlib import Path

import numpy as np
from scipy.special import ndtr, erfcx
from scipy.stats import exponnorm
from winning_duration import run, score


def forecast(sample,y):
    values = np.asarray(sample)
    mean = values.mean()
    residual = values-mean
    sd = np.sqrt(np.mean(residual**2))
    # Match the first three moments when feasible, cap the delay SD at 90% of total SD.
    tau = min(.9*sd, np.cbrt(max(0.,np.mean(residual**3))/2))
    sigma = np.sqrt(sd**2-tau**2)
    mu = mean-tau
    z = (y-mu)/sigma
    normal = ndtr(z)
    partial = (y-mu)*normal+sigma*np.exp(-z*z/2)/np.sqrt(2*np.pi)
    if tau<=1e-6*sd:
        cdf,median,half_distance = normal,mu,sigma/np.sqrt(np.pi)
    else:
        law = exponnorm(tau/sigma,loc=mu,scale=sigma)
        cdf,median = law.cdf(y),law.median()
        half_distance = sigma/np.sqrt(np.pi)+.5*tau*erfcx(sigma/tau)
    crps = mean-y+2*(partial-tau*cdf)-half_distance
    assert crps>=0 and 0<=cdf<=1
    return crps,float(.1<=cdf<=.9),abs(y-median)


def replay(path,control):
    def compare(sample,y):
        baseline = score(sample,y)
        crps,coverage,error = forecast(sample,y)
        i = int(control=="lognormal")
        return [baseline[i],crps,baseline[i+2],coverage,baseline[i+4],error]
    return run(path,compare,(control,"exgaussian"),4)


if __name__=="__main__":
    print(json.dumps({c:replay(Path(sys.argv[1]),c) for c in ("empirical","lognormal")},indent=2))
