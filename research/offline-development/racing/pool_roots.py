"""Numerical verification of the two earlier-window racing ensemble weights."""
import json
import sys
from pathlib import Path
import numpy as np
from scipy.optimize import brentq,bisect,newton,golden
from finish_pool import replay


def estimate(history):
    p,exposure=map(np.concatenate,zip(*history))
    delta=p[:,1]-p[:,0]
    def objective(w):
        if w<0 or w>1:
            return np.inf
        return -exposure@np.log(p[:,0]+w*delta)+2*w*w
    def ratio(w):
        return delta/(p[:,0]+w*delta)
    def grad(w):
        return 4*w-exposure@ratio(w)
    def hess(w):
        return 4+exposure@ratio(w)**2
    def third(w):
        return -2*exposure@ratio(w)**3
    g0,g1=grad(0),grad(1)
    if g0>=0 or g1<=0:
        return dict(optimum="endpoint",weight=0. if g0>=0 else 1.,end_derivatives=[g0,g1])
    ref=brentq(grad,0,1,xtol=1e-14)
    # For golden search, establish an interior bracket by a deterministic grid.
    grid=np.linspace(0,1,101)
    k=np.argmin([objective(v) for v in grid])
    assert 0<k<len(grid)-1
    methods=dict(golden=golden(objective,brack=grid[k-1:k+2],tol=1e-10),
                 bisection=bisect(grad,0,1,xtol=1e-13),newton=newton(grad,.5,fprime=hess),
                 halley=newton(grad,.5,fprime=hess,fprime2=third),secant=newton(grad,.45,x1=.55))
    return dict(optimum="interior",weight=ref,end_derivatives=[g0,g1],
                methods={key:dict(weight=w,error=abs(w-ref),objective_delta=objective(w)-objective(ref)) for key,w in methods.items()})


def run(path):
    checks=[]
    def record(history):
        result=estimate(history)
        checks.append(result)
        return result["weight"]
    fit=replay(path,True,export_fit=True,final_estimator=record)
    later=replay(path,False,freeze=fit)
    old=json.loads(Path(__file__).with_name("frozen_pool_results.json").read_text())
    assert later["fixture_sha256"]==old["later"]["fixture_sha256"]
    return dict(verification=checks,earlier_fit=fit,later=later)


if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2,allow_nan=False))
