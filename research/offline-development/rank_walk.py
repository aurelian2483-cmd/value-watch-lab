"""Result-only stationary and single-step opponent credit over the past 365 days."""
from collections import deque
from datetime import timedelta

import numpy as np
from scipy.sparse import coo_matrix


class RankWalk:
    def __init__(self):
        self.games = deque()

    def add(self,day,first,second,sign):
        assert first!=second and sign in (-1,0,1)
        assert not self.games or self.games[-1][0]<=day
        self.games.append((day,first,second,sign))

    def ratings(self,day):
        while self.games and self.games[0][0]<day-timedelta(days=365):
            self.games.popleft()
        if not self.games:
            return {},{}
        assert self.games[-1][0]<day
        teams = sorted({t for _,a,b,_ in self.games for t in (a,b)})
        ix = {t:i for i,t in enumerate(teams)}
        a,b,y = np.array([(ix[a],ix[b],y) for _,a,b,y in self.games]).T
        src,dst = np.r_[a,b],np.r_[b,a]
        w = np.r_[(1-y)/2,(1+y)/2]
        return self.score_edges(teams,src,dst,w)

    def score_edges(self,teams,src,dst,w):
        n = len(teams)
        totals = np.bincount(src,w,minlength=n)
        matrix = coo_matrix((w/np.maximum(totals[src],1e-30),(dst,src)),shape=(n,n)).tocsr()
        uniform = np.full(n,1/n)
        state = uniform.copy()
        def step(x):
            return .15*uniform+.85*(matrix@x+uniform*x[totals==0].sum())
        single = step(state)
        for _ in range(250):
            after = step(state)
            if np.abs(after-state).sum()<1e-12:
                break
            state = after
        else:
            raise ArithmeticError("Rank walk did not converge")
        assert abs(after.sum()-1)<1e-11 and (after>0).all()
        return tuple(dict(zip(teams,np.log(n*mass))) for mass in (single,after))


def gaps(ratings,a,b):
    return [r.get(a,0.)-r.get(b,0.) for r in ratings]
