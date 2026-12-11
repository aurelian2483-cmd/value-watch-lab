"""Independent Gaussian skill marginals updated with truncated performance differences."""
from collections import defaultdict
import numpy as np
from scipy.special import ndtr, ndtri

class Ratings:
    def __init__(self):
        self.state = {}

    def prior(self, team, day):
        if team not in self.state:
            return 0., .5
        stamp, mu, variance = self.state[team]
        days = (day-stamp).days
        assert days>=0
        return mu, min(.5,variance+.0005*days)

    def issue(self, day, a, b, thresholds):
        ma, va = self.prior(a,day)
        mb, vb = self.prior(b,day)
        scale = np.sqrt(1+va+vb)
        low, high = (np.array(thresholds)-(ma-mb))/scale
        p = np.array([ndtr(-high),ndtr(high)-ndtr(low),ndtr(low)])
        assert np.all(p>=0) and abs(p.sum()-1)<1e-12
        return p,(a,b,ma,mb,va,vb,scale,low,high)

    @staticmethod
    def factors(context, label):
        a,b,ma,mb,va,vb,scale,low,high = context
        lo,hi = [(high,np.inf),(low,high),(-np.inf,low)][label]
        phi = lambda x: np.exp(-.5*x*x)/np.sqrt(2*np.pi)
        plo,phi_hi = phi(lo),phi(hi)
        mass = ndtr(-lo)-ndtr(-hi) if lo>=0 else ndtr(hi)-ndtr(lo)
        shift = (plo-phi_hi)/mass
        tail = (lo*plo if np.isfinite(lo) else 0.)-(hi*phi_hi if np.isfinite(hi) else 0.)
        reduction = shift**2-tail/mass
        out = []
        for team,mu,var,sign in [(a,ma,va,1),(b,mb,vb,-1)]:
            updated_var = var*(1-var*reduction/scale**2)
            updated_mu = mu+sign*var*shift/scale
            assert 0<updated_var<=var+1e-12
            out.append((team,1/updated_var-1/var,updated_mu/updated_var-mu/var))
        return out

    def release(self, day, factors):
        totals = defaultdict(lambda:np.zeros(2))
        for team,precision,info in factors:
            totals[team] += [precision,info]
        for team,(precision,info) in totals.items():
            mu,var = self.prior(team,day)
            updated = 1/(1/var+precision)
            self.state[team] = day,updated*(mu/var+info),updated


def base_thresholds(base):
    return ndtri([base[2],1-base[0]]) if base[1] else np.repeat(ndtri(base[2]),2)
