"""Regularized HITS on loser-to-winner credit, with opponent-quality and hub contrasts."""
import numpy as np
from scipy.linalg import eigh

from rank_walk import RankWalk


class Hits(RankWalk):
    def score_edges(self,teams,src,dst,w):
        n = len(teams)
        # One uniform pseudo-loss per participant connects disconnected components.
        matrix = np.full((n,n),1/n)
        np.add.at(matrix,(src,dst),w)
        _,vectors = eigh(matrix.T@matrix,subset_by_index=[n-1,n-1])
        authority = vectors[:,0]
        if authority.sum()<0:
            authority = -authority
        hub = matrix@authority
        assert (authority>0).all() and (hub>0).all()
        log_authority = np.log(authority/authority.mean())
        log_hub = np.log(hub/hub.mean())
        return dict(zip(teams,log_authority)),dict(zip(teams,(log_authority-log_hub)/2))
