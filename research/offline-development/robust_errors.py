"""Lagged robust surprise on a fixed window of comparable pre-event scoring errors."""
from collections import defaultdict, deque
import numpy as np

NAMES = ("unscaled_surprise","mad_surprise","percentile_surprise")


class RecentErrors:
    def __init__(self):
        self.history = defaultdict(lambda:deque(maxlen=13))

    def append(self, day, team, value):
        history = self.history[team]
        assert not history or history[-1][0]<day
        history.append((day,value))

    def signals(self, day, team):
        history = self.history[team]
        assert not history or history[-1][0]<day
        if len(history)<13 or (day-history[0][0]).days>365:
            return np.zeros(3),False
        values = np.array([value for _,value in history])
        last, ref = values[-1],values[:-1]
        center = np.median(ref)
        difference = last-center
        scale = 1.4826*np.median(np.abs(ref-center))
        percentile = (np.sum(ref<last)+.5*np.sum(ref==last))/len(ref)
        thresholds = [abs(difference)>=1.5, scale>1e-10 and abs(difference)>=1.5*scale,
                      percentile<=.10 or percentile>=.90]
        return np.sign(difference)*np.array(thresholds), True
