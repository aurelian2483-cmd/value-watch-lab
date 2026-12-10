"""Compare prior residual trigger definitions on delayed decisive Elo outcomes."""
import json
import sys
from collections import defaultdict,deque
from datetime import timedelta
from functools import partial
from itertools import groupby
from pathlib import Path
import numpy as np
from scipy.special import expit,logit
from alarm_sports import run
from robust_errors import RecentErrors,NAMES


def forecasts(rows,delay,index):
    history,pending = RecentErrors(),deque()
    for day,batch in groupby(rows,key=lambda r:r[0]):
        while pending and pending[0][0]+timedelta(days=delay)<=day:
            observed,errors = pending.popleft()
            for t,values in errors.items():
                history.append(observed,t,np.mean(values))
        errors = defaultdict(list)
        for _,season,a,b,y,base in batch:
            p = base[0]/(1-base[1])
            signal = history.signals(day,a)[0][index]-history.signals(day,b)[0][index]
            adjusted = base
            if signal:
                q = expit(logit(p)+.15*signal)
                adjusted = [(1-base[1])*q,base[1],(1-base[1])*(1-q)]
            yield day,season,y,[base,adjusted],int(signal)
            if y!=1:
                z = (float(y==0)-p)/np.sqrt(p*(1-p))
                errors[a].append(z)
                errors[b].append(-z)
        pending.append((day,errors))


if __name__=="__main__":
    print(json.dumps({name:run(Path(sys.argv[1]),partial(forecasts,index=i),name,len(NAMES))
                      for i,name in enumerate(NAMES)},indent=2))
