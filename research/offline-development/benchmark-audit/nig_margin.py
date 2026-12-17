"""Matched NIG goal-margin replay with the existing seasonal fitting protocol."""
import json
import sys
from pathlib import Path
import numpy as np
from scipy.special import k1e
from scipy.integrate import quad_vec
import margin_shapes

SHAPES = ["normal","nig_1_0","nig_4_0","nig_2_-1","nig_2_1"]
NAMES = ["source_recent_form",*SHAPES,"frozen_symmetric_choice","frozen_asymmetric_choice","half_best_nig_or_normal"]
NODES, WEIGHTS = np.polynomial.legendre.leggauss(24)


def parameters(shape):
    _, a, b = shape.split("_")
    a, b = float(a),float(b)
    g = np.sqrt(a*a-b*b)
    return a,b,g,b/g,a/g**1.5


def probability(z,shape):
    if shape=="normal":
        return margin_shapes.cdf(z,shape)
    a,b,g,mean,sd = parameters(shape)
    limit = mean+sd*z
    def integrand(offset):
        x = limit-offset
        radius = np.hypot(1,x)
        return a/np.pi*k1e(a*radius)/radius*np.exp(g+b*x-a*radius)
    values,error = quad_vec(integrand,0,np.inf,epsabs=1e-13,epsrel=1e-13)
    assert error<1e-10
    return values


def mass(lo,hi,shape):
    if shape=="normal":
        return margin_shapes.interval(lo,hi,shape)
    a,b,g,mean,sd = parameters(shape)
    half = (hi-lo)/2
    x = mean + sd*((hi+lo)[:,None]/2+half[:,None]*NODES)
    radius = np.hypot(1,x)
    density = a/np.pi*k1e(a*radius)/radius*np.exp(g+b*x-a*radius)
    return sd*half*(density@WEIGHTS)


if __name__=="__main__":
    reflect = {"nig_2_-1":"nig_2_1","nig_2_1":"nig_2_-1"}
    print(json.dumps(margin_shapes.run(Path(sys.argv[1]),SHAPES,NAMES,probability,mass,reflect),indent=2))
