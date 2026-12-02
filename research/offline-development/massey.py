"""Least-squares margin ratings. Unconnected comparisons have no identified contrast."""
from datetime import timedelta
from collections import deque

import numpy as np
from scipy.sparse import coo_matrix, eye
from scipy.sparse.csgraph import connected_components
from scipy.sparse.linalg import spsolve

class Margins:
    def __init__(self):
        self.items = deque()

    def add(self,day,a,b,margin):
        assert a!=b and np.isfinite(margin) and (not self.items or day>=self.items[-1][0])
        self.items.append((day,a,b,margin))

    def solve(self,day,penalty=0.,huber=None):
        while self.items and self.items[0][0]<day-timedelta(days=365):
            self.items.popleft()
        if not self.items:
            return {}
        assert self.items[-1][0]<day
        teams = sorted({t for _,a,b,_ in self.items for t in (a,b)})
        index = {team:i for i,team in enumerate(teams)}
        a,b = np.array([(index[a],index[b]) for _,a,b,_ in self.items]).T
        y = np.array([m for _,_,_,m in self.items])
        n = len(teams)
        row = np.arange(len(y))
        x = coo_matrix((np.r_[np.ones(len(y)),-np.ones(len(y))],(np.r_[row,row],np.r_[a,b])),shape=(len(y),n)).tocsr()
        components,labels = connected_components(x.T@x,directed=False)
        # Pin one arbitrary team per component, then centre the solution within that component.
        keep = np.ones(n,dtype=bool)
        if not penalty:
            keep[np.unique(labels,return_index=True)[1]]=False
        design = x[:,keep]
        beta = np.zeros(design.shape[1])
        for step in range(100):
            residual = y-design@beta
            weights = np.ones(len(y)) if huber is None else np.minimum(1,huber/np.maximum(np.abs(residual),1e-12))
            wt = design.T.multiply(weights)
            new = spsolve((wt@design+penalty*eye(len(beta))).tocsc(),wt@y)
            change = np.max(np.abs(new-beta))
            beta = new
            if huber is None or change<1e-8:
                break
        else:
            raise ArithmeticError("Huber iteration did not converge")
        rating = np.zeros(n)
        rating[keep] = beta
        for c in range(components):
            mask = labels==c
            rating[mask] -= rating[mask].mean()
        return {t:(rating[i],labels[i]) for t,i in index.items()}

def gap(ratings,a,b):
    if a not in ratings or b not in ratings or ratings[a][1]!=ratings[b][1]:
        return None
    return ratings[a][0]-ratings[b][0]
