"""Online penalized least-squares segmentation with PELT pruning."""
import numpy as np


class Segments:
    def __init__(self, penalty=6., prune=True):
        self.penalty = penalty
        self.prune = prune
        self.total = [0.]
        self.square = [0.]
        self.cost = [-penalty]
        self.candidates = [0]
        self.start = 0

    def add(self, value):
        n = len(self.total)
        total = self.total[-1]+value
        square = self.square[-1]+value*value
        costs = []
        for k in self.candidates:
            sse = square-self.square[k]-(total-self.total[k])**2/(n-k)
            costs.append(self.cost[k]+max(0.,sse))
        best = min(range(len(costs)),key=costs.__getitem__)
        self.start = self.candidates[best]
        optimum = costs[best]+self.penalty
        if self.prune:
            self.candidates = [k for k,c in zip(self.candidates,costs) if c<=optimum+1e-10]
        self.candidates.append(n)
        self.total.append(total)
        self.square.append(square)
        self.cost.append(optimum)

    def estimate(self, split):
        k = self.start if split else 0
        return (self.total[-1]-self.total[k])/(4+len(self.total)-1-k)


class BayesianChanges:
    """Gaussian segment means with exact run-length mixture and constant hazard."""
    def __init__(self,hazard=1/24):
        self.hazard = hazard
        self.weights = np.array([1.])
        self.sums = np.array([0.])
        self.length = np.array([0.])

    def estimate(self):
        return (1-self.hazard)*(self.weights@(self.sums/(4+self.length)))

    def add(self,value):
        if self.length[-1]==0:
            weights,sums,length = self.weights,self.sums,self.length
        else:
            weights = np.r_[self.hazard,(1-self.hazard)*self.weights]
            sums,length = np.r_[0.,self.sums],np.r_[0.,self.length]
        precision = 4+length
        var = 1+1/precision
        log_likelihood = -.5*((value-sums/precision)**2/var+np.log(var))
        posterior = weights*np.exp(log_likelihood-log_likelihood.max())
        self.weights = posterior/posterior.sum()
        self.sums,self.length = sums+value,length+1
