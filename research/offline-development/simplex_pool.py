"""Learn a linear opinion pool on earlier realised probabilities."""
import numpy as np
from scipy.optimize import minimize_scalar


def project(v):
    s=np.sort(v)[::-1]
    adj=(np.cumsum(s)-1)/np.arange(1,len(v)+1)
    return np.maximum(v-adj[np.flatnonzero(s>adj)[-1]],0)


def train(history,k):
    uniform=np.full(k,1/k)
    if not history:
        return uniform,dict(training=0)
    a=np.vstack(history)
    assert np.all(a>0) and a.shape[1]==k
    def loss(w):
        return -np.log(a@w).mean()+.01*np.sum((w-uniform)**2)
    def grad(w):
        return -(a/(a@w)[:,None]).mean(axis=0)+.02*(w-uniform)
    def gap(w,g):
        return float(w@g-g.min())
    w=uniform.copy()
    step=1.
    for iteration in range(1000):
        g=grad(w)
        if gap(w,g)<1e-9:
            break
        proposal=project(w-step*g)
        d=proposal-w
        if loss(proposal)<=loss(w)+.0001*g@d+1e-15:
            w=proposal
            step=min(100.,1.25*step)
        else:
            step*=.5
    # Fixed budget for the conditional-gradient comparison; retain its residual error.
    fw=uniform.copy()
    for j in range(250):
        g=grad(fw)
        if gap(fw,g)<1e-9:
            break
        d=np.eye(k)[np.argmin(g)]-fw
        opt=minimize_scalar(lambda t:loss(fw+t*d),bounds=(0.,1.),method="bounded")
        fw+=min((0.,opt.x,1.),key=lambda t:loss(fw+t*d))*d
    assert np.isclose(w.sum(),1) and min(w)>=0
    return w,dict(training=len(a),weights=w.tolist(),projected_gap=gap(w,grad(w)),
                  projected_iterations=iteration+1,fw_weights=fw.tolist(),fw_gap=gap(fw,grad(fw)),
                  fw_iterations=j+1,fw_minus_projected_objective=loss(fw)-loss(w))


def realized(p,y):
    return p[np.arange(len(y)),:,y]
