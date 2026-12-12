"""One-step errors from released decisive-outcome cohorts applied to sport-specific Elo."""
import json
import sys
from collections import defaultdict, deque
from datetime import timedelta
from itertools import groupby
from pathlib import Path

import numpy as np
from scipy.special import expit, logit
from alarm_sports import run


def forecasts(rows, delay, theta, moving):
    state, pending = {}, deque()
    for day, group in groupby(rows, key=lambda r:r[0]):
        while pending and pending[0][0]+timedelta(days=delay) <= day:
            day_seen, evidence = pending.popleft()
            state.update({team:(day_seen,error) for team,error in evidence.items()})
        def correction(team):
            if team in state and (day-state[team][0]).days <= 180:
                return theta*state[team][1]
            return 0.
        totals = defaultdict(lambda:np.zeros(2))
        evidence = {}
        for _,season,a,b,outcome,base in group:
            p = base[0]/(1-base[1])
            # Each participant's forecast is on the standardized decisive-error scale.
            diff = (correction(a)-correction(b))/2
            shift = np.clip(diff/np.sqrt(p*(1-p)), -.75, .75)
            q = expit(logit(p)+shift)
            adjusted = [(1-base[1])*q,base[1],(1-base[1])*(1-q)] if shift else base
            yield day,season,outcome,[base,adjusted],float(shift)
            if outcome != 1:
                delta = float(outcome==0)-p
                totals[a] += delta, p*(1-p)
                totals[b] += -delta, p*(1-p)
        for team,(residual,variance) in totals.items():
            z = residual/np.sqrt(variance)
            evidence[team] = z-correction(team) if moving else z
        pending.append((day,evidence))


if __name__ == "__main__":
    results = {}
    for moving in [False,True]:
        for theta in [.20,-.20]:
            label = ("ma" if moving else "ar")+("_positive" if theta>0 else "_negative")
            def predict(rows, delay):
                return forecasts(rows,delay,theta,moving)
            results[label] = run(Path(sys.argv[1]),predict,label,4)
    print(json.dumps(results,indent=2))
