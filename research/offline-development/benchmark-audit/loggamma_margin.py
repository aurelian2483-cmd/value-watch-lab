"""Fit standardised log-gamma goal-margin distributions on earlier seasons."""
import json
import sys
from pathlib import Path

import numpy as np
from scipy.special import digamma, gammainc, gammaincc, polygamma

import margin_shapes

SHAPES = ["normal","left_2","left_8","right_2","right_8"]
NAMES = ["source_recent_form",*SHAPES,"prior_left_choice","prior_right_choice","half_prior_best"]
REFLECT = {s:s.replace("left","right") if "left" in s else s.replace("right","left") for s in SHAPES}


def probability(z,shape):
    if shape=="normal":
        return margin_shapes.cdf(z,shape)
    side,k = shape.split("_")
    k = float(k)
    direction = 1 if side=="left" else -1
    argument = np.exp(digamma(k)+direction*np.sqrt(polygamma(1,k))*z)
    return gammainc(k,argument) if side=="left" else gammaincc(k,argument)


def mass(lo,hi,shape):
    return np.where(lo>0,probability(-lo,REFLECT[shape])-probability(-hi,REFLECT[shape]),
        probability(hi,shape)-probability(lo,shape))


if __name__=="__main__":
    print(json.dumps(margin_shapes.run(Path(sys.argv[1]),SHAPES,NAMES,probability,mass,REFLECT),indent=2))
