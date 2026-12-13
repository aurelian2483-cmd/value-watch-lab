"""Opponent-symmetric categorical transitions with delayed cohort updates."""
import json
import sys
from collections import defaultdict, deque
from datetime import timedelta
from itertools import groupby
from pathlib import Path

import numpy as np
from alarm_sports import run


def issue(rows, delay):
    counts = defaultdict(lambda:np.zeros((2,3)))
    previous, pending = {}, deque()
    for day, group in groupby(rows, key=lambda row:row[0]):
        while pending and pending[0][0]+timedelta(days=delay)<=day:
            played, observations = pending.popleft()
            outcomes = defaultdict(set)
            for team, last, base, y in observations:
                for context in ["all",last]:
                    count = counts[team,context]
                    count[0,y] += 1
                    count[1] += base
                outcomes[team].add(y)
            for team, labels in outcomes.items():
                previous[team] = played, next(iter(labels)) if len(labels)==1 else "mixed"
        observations = []
        for _,season,a,b,y,prob in group:
            base = np.asarray(prob)
            weights = np.ones((2,3))
            for team,reverse in [(a,False),(b,True)]:
                played,last = previous.get(team,(day,"cold"))
                if (day-played).days>180:
                    last = "cold"
                side = slice(None,None,-1 if reverse else 1)
                for j,context in enumerate(["all",last]):
                    actual,expected = counts[team,context]
                    weights[j] *= ((4+actual)/(4+expected))[side]
                observations.append((team,last,base[side],2-y if reverse else y))
            q = base*np.sqrt(weights)
            q /= q.sum(axis=1,keepdims=True)
            yield day,season,y,[base,q[0],q[1],(base+q[1])/2]
        pending.append((day,observations))


if __name__=="__main__":
    results = {}
    for j,name in enumerate(["marginal","transition","half_transition"],1):
        def predictor(rows,delay):
            for d,s,y,p in issue(rows,delay):
                yield d,s,y,[p[0],p[j]],int(np.max(abs(p[0]-p[j]))>1e-12)
        results[name] = run(Path(sys.argv[1]),predictor,name,3)
    print(json.dumps(results,indent=2))
