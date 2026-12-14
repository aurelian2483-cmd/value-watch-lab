"""Estimate changes in delayed sport-specific Elo residuals."""
import json
import sys
from collections import defaultdict,deque
from datetime import timedelta
from itertools import groupby
from pathlib import Path
import numpy as np
from scipy.special import expit,logit
from alarm_sports import run
from change_segments import Segments


def predict(rows,delay,split,weight):
    history,pending = {},deque()
    for day,batch in groupby(rows,key=lambda r:r[0]):
        while pending and pending[0][0]+timedelta(days=delay)<=day:
            played,totals = pending.popleft()
            for t,(err,var) in totals.items():
                if t not in history or (played-history[t][0]).days>180:
                    state = Segments()
                else:
                    state = history[t][1]
                state.add(err/np.sqrt(var))
                history[t] = played,state
        def form(t):
            if t in history and (day-history[t][0]).days<=180:
                return history[t][1].estimate(split)
            return 0.
        updates = defaultdict(lambda:np.zeros(2))
        for _,s,a,b,y,p in batch:
            base = np.asarray(p)
            decisive = p[0]/(1-p[1])
            shift = np.clip((form(a)-form(b))/(2*np.sqrt(decisive*(1-decisive))),-.75,.75)
            q = expit(logit(decisive)+shift)
            adjusted = np.array([(1-p[1])*q,p[1],(1-p[1])*(1-q)])
            yield day,s,y,[base,(1-weight)*base+weight*adjusted],float(shift)
            if y!=1:
                err = float(y==0)-decisive
                var = decisive*(1-decisive)
                updates[a] += err,var
                updates[b] += -err,var
        pending.append((day,updates))


if __name__=="__main__":
    result = {}
    for name,split,weight in [("no_change",False,1.),("pelt",True,1.),("half_pelt",True,.5)]:
        result[name] = run(Path(sys.argv[1]),lambda rows,delay:predict(rows,delay,split,weight),name,3)
    print(json.dumps(result,indent=2))
