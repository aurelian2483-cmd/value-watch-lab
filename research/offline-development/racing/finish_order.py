"""Independent latent finish times conditional on the recorded runners."""
import json
import sys
from pathlib import Path
import numpy as np
from scipy.special import ndtr,log_ndtr
from early_position import analyze,features
from hong_kong import load
from pace_pressure import evaluate

LOCAL_NODES,LOCAL_WEIGHTS = np.polynomial.legendre.leggauss(32)
# Eight panels resolve the narrow win density as the field size increases.
NODES = ((LOCAL_NODES[None,:]+1+2*np.arange(8)[:,None])/8-1).ravel()
WEIGHTS = np.tile(LOCAL_WEIGHTS/8,8)


def ranks(logits,delay, nodes=NODES, weights=WEIGHTS):
    # Match the variance of the standard extreme-value noise behind Plackett-Luce.
    sd = np.pi/np.sqrt(6)
    tau = delay*sd
    sigma = sd*np.sqrt(1-delay**2)
    location = -logits-tau
    low,high = location.min()-12*sd,location.max()+max(12*sd,40*tau)
    half = (high-low)/2
    times = (high+low)/2+half*nodes
    z = (times-location[:,None])/sigma
    if tau:
        term = np.exp(-z*sigma/tau+.5*(sigma/tau)**2+log_ndtr(z-sigma/tau))
        cdf,density = ndtr(z)-term,term/tau
    else:
        cdf,density = ndtr(z),np.exp(-.5*z*z)/(sigma*np.sqrt(2*np.pi))
    # For each runner and time, count up to three opponents finishing earlier.
    mass = np.zeros((4,*cdf.shape))
    mass[0] = 1.
    for j,probability in enumerate(cdf):
        before = np.broadcast_to(probability,cdf.shape).copy()
        before[j] = 0
        mass[1:] = mass[1:]*(1-before)+mass[:-1]*before
        mass[0] *= 1-before
    integrals = half*(mass*density)@weights
    win,place = integrals[0],integrals.sum(axis=0)
    assert abs(win.sum()-1)<1e-9 and abs(place.sum()-4)<1e-9
    assert np.all((win>0)&(place<1)&(win<=place))
    return win,place


def replay(path):
    races = load(path)[0]
    days = sorted({r[0] for r in races})
    out = {}
    for name,through in [("earlier",days[-121]),("later",None)]:
        out[name] = {}
        history,coverage = features([r for r in races if through is None or r[0]<=through])
        zero = {k:(np.zeros_like(v),n) for k,(v,n) in history.items()}
        for law,delay in [("normal_finish",0.),("delayed_finish",.5)]:
            out[name][law] = analyze(path,lambda _: (zero,coverage.copy()),law,"prior_sectional_runners",base_offsets=history,
                base_label="going_draw_sectional",through=through,comparisons=16,challenger_ranks=lambda x:ranks(x,delay))
        out[name]["inside_rival_comparison"] = evaluate(path,through is not None,finish_laws={
            "normal_finish":lambda x:ranks(x,0.), "delayed_finish":lambda x:ranks(x,.5)})
    return out


if __name__=="__main__":
    print(json.dumps(replay(Path(sys.argv[1])),indent=2))
