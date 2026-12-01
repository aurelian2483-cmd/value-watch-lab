"""Opponent-adjusted, result-only ratings on elapsed match dates."""
from collections import deque
from datetime import timedelta

import numpy as np
from scipy.sparse import coo_matrix, eye
from scipy.sparse.linalg import spsolve

class Colley:
    def __init__(self):
        self.games = deque()

    def record(self, played, home, away, result):
        assert home != away and result in (-1,0,1)
        assert not self.games or self.games[-1][0] <= played
        self.games.append((played, home, away, result))

    def ratings(self, day):
        while self.games and self.games[0][0] < day-timedelta(days=365):
            self.games.popleft()
        if not self.games:
            return {}
        assert self.games[-1][0] < day
        teams = sorted({t for _,a,b,_ in self.games for t in (a,b)})
        index = {t:i for i,t in enumerate(teams)}
        a,b,y = np.asarray([(index[a],index[b],y) for _,a,b,y in self.games]).T
        n = len(teams)
        count = np.ones(len(a))
        matrix = coo_matrix((np.r_[count,count,-count,-count],(np.r_[a,b,a,b],np.r_[a,b,b,a])),shape=(n,n)).tocsc()
        rhs = 1 + .5*(np.bincount(a,y,minlength=n)-np.bincount(b,y,minlength=n))
        solution = spsolve(matrix+2*eye(n,format="csc"),rhs)
        assert np.isfinite(solution).all() and abs(solution.mean()-.5)<1e-10
        return dict(zip(teams,solution))

def difference(ratings, a, b):
    return ratings.get(a,.5)-ratings.get(b,.5)
