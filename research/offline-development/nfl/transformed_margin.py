"""Prior-season Yeo-Johnson normal margin model for regular-season NFL games."""
import json
import sys
from pathlib import Path
import numpy as np
from scipy.optimize import minimize_scalar
from scipy.special import ndtr
from scipy.stats import yeojohnson, yeojohnson_llf
from margin_distribution import audit


def fit(z):
    opt = minimize_scalar(lambda v: -yeojohnson_llf(v,z),bounds=(0,2),method="bounded")
    assert opt.success
    power = opt.x
    obs = yeojohnson(z,power)
    center,scale = obs.mean(),obs.std()
    def lower(x):
        return ndtr((yeojohnson(x,power)-center)/scale)
    def reflected(x):
        return ndtr((center-yeojohnson(-x,power))/scale)
    return (lower,reflected), dict(power=power,center=center,scale=scale,training=len(z))


if __name__=="__main__":
    names = ["home_elo","normal_margin","yj_margin","half_yj_elo"]
    print(json.dumps(audit(Path(sys.argv[1]),names,season_tail_fit=fit),indent=2,allow_nan=False))
