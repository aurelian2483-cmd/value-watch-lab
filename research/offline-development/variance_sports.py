"""Compare fixed shrinkage with shrinkage activated by previous excess squared Elo error."""
import json
import sys
from collections import defaultdict, deque
from datetime import timedelta
from functools import partial
from itertools import groupby
from pathlib import Path
import numpy as np
from alarm_sports import run


def forecasts(rows, delay, conditional):
    state, pending = {}, deque()
    def level(team, day):
        if team in state and (day-state[team][0]).days <= 180:
            return state[team][1]
        return 1.
    for day, batch in groupby(rows,key=lambda r:r[0]):
        while pending and pending[0][0]+timedelta(days=delay)<=day:
            earlier, errors = pending.popleft()
            for team, values in errors.items():
                state[team] = earlier, .85*level(team,earlier)+.15*np.mean(values)
        errors = defaultdict(list)
        for _, season, a, b, y, base in batch:
            p = base[0]/(1-base[1])
            active = not conditional or .5*(level(a,day)+level(b,day))>1.25
            adjusted = base
            if active:
                q = .9*p+.05
                adjusted = [(1-base[1])*q,base[1],(1-base[1])*(1-q)]
            yield day,season,y,[base,adjusted],int(active)
            if y != 1:
                error = (float(y==0)-p)**2/(p*(1-p))
                errors[a].append(error)
                errors[b].append(error)
        pending.append((day,errors))


if __name__=="__main__":
    result = {name:run(Path(sys.argv[1]),partial(forecasts,conditional=flag),name,2)
              for flag,name in [(True,"variance_trigger"),(False,"always_shrink")]}
    print(json.dumps(result,indent=2))
