"""Rank-dependent Plackett-Luce probabilities conditional on a recorded starting field."""
import numpy as np
from hong_kong import orders


def inclusion(weights,scales):
    weights = np.asarray(weights)
    n = len(weights)
    inclusion = np.zeros(n)
    stages = [weights**s for s in scales]
    for k in range(1,5):
        seq = orders(n,k)
        probability = np.ones(seq.shape[1])
        for j,w in enumerate(stages[:k]):
            denominator = w.sum()-w[seq[:j]].sum(axis=0)
            probability *= w[seq[j]]/denominator
        inclusion += np.bincount(seq[-1],weights=probability,minlength=n)
    assert abs(inclusion.sum()-4)<1e-10 and np.all((inclusion>0)&(inclusion<1))
    return inclusion


def learn(fields):
    """Freeze rank slopes at the start of each 20-date block using earlier dated fields."""
    from itertools import groupby
    from scipy.optimize import minimize_scalar
    from scipy.special import logsumexp
    archive,chosen,receipts = [],{},[]
    separate,pooled = np.ones(3),np.ones(3)
    for i,(day,cohort) in enumerate(groupby(fields,key=lambda item:item[0])):
        if i and i%20==0:
            strengths,winners = map(np.array,zip(*archive))
            def fit(stages):
                x = strengths[:,stages].reshape(-1,16)
                y = winners[:,stages].reshape(-1)
                def cost(power):
                    return np.sum(logsumexp(power*x,axis=1)-power*y)+10*(power-1)**2
                res = minimize_scalar(cost,method="bounded",bounds=(.35,2.5))
                if not res.success:
                    raise ArithmeticError(res.message)
                return res.x
            pooled = np.full(3,fit([0,1,2]))
            separate = np.array([fit([j]) for j in range(3)])
            receipts.append(dict(date=day,prior_fields=len(archive),pooled=pooled.tolist(),separate=separate.tolist()))
        pending = []
        for _,rid,strength,rank in cohort:
            chosen[rid] = (np.r_[1.,pooled],np.r_[1.,separate])
            by_rank = strength[np.argsort(rank)]
            rows = np.full((3,16),-np.inf)
            for j in range(3):
                remaining = by_rank[j+1:]
                rows[j,:len(remaining)] = remaining
            pending.append((rows,by_rank[1:4]))
        archive.extend(pending)
    return chosen,receipts
