"""Prior-only Platt and identity-regularized binned isotonic calibration."""
import numpy as np
from scipy.optimize import isotonic_regression, minimize
from scipy.special import expit,logit

def calibrate(training,targets,probabilities,symmetric=False):
    x = np.asarray(training,float)
    y = np.asarray(targets,float)
    if symmetric:
        # Preserve participant-exchange symmetry; paired pseudo-observations total one match.
        x,y = np.r_[x,1-x],np.r_[y,1-y]
    weight = .5 if symmetric else 1.
    raw = logit(x)
    def objective(theta):
        intercept,slope = theta
        z = intercept+slope*raw
        loss = weight*(np.logaddexp(0,z)-y*z).sum()+2*(intercept**2+(slope-1)**2)
        err = weight*(expit(z)-y)
        return loss,np.array([err.sum()+4*intercept,err@raw+4*(slope-1)])
    fit = minimize(objective,[0.,1.],jac=True,method="L-BFGS-B",bounds=[(-3,3),(0,5)])
    if not fit.success:
        raise ArithmeticError(fit.message)
    # Symmetrize the aggregated bins below when either participant can be listed first.
    centers = (np.arange(20)+.5)/20
    idx = np.clip(np.floor(20*x).astype(int),0,19)
    counts = np.bincount(idx,minlength=20)*weight
    wins = np.bincount(idx,weights=y,minlength=20)*weight
    if symmetric:
        wins = .5*(wins+(counts-wins)[::-1])
        counts = .5*(counts+counts[::-1])
    masses = counts+10
    fitted = isotonic_regression((wins+10*centers)/masses,weights=masses).x
    p = np.asarray(probabilities)
    sigmoid = expit(fit.x[0]+fit.x[1]*logit(p))
    iso = np.interp(p,centers,fitted)
    assert np.all((iso>0)&(iso<1)) and np.all(np.diff(fitted)>=0)
    return sigmoid,iso,dict(training=len(targets),platt=fit.x.tolist(),bin_probabilities=fitted.tolist())
