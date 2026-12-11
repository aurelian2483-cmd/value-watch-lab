"""Delayed Gaussian skill corrections relative to sport-specific Elo thresholds."""
import json
import sys
from collections import deque
from datetime import timedelta
from functools import partial
from itertools import groupby
from pathlib import Path
import numpy as np
from alarm_sports import run,nfl
from gaussian_rating import Ratings,base_thresholds


def forecasts(rows,delay,pool,static=False,neutral=()):
    ratings,pending = Ratings(),deque()
    for day,batch in groupby(rows,key=lambda r:r[0]):
        while pending and pending[0][0]<=day:
            release,factors = pending.popleft()
            ratings.release(release,factors)
        factors = []
        for _,season,a,b,y,base in batch:
            reference = base
            if static:
                if delay==42:
                    reference = [.5,0.,.5]
                else:
                    tie = .005 if delay==2 else .01
                    home = .5 if (day,a,b) in neutral else .56
                    reference = [(1-tie)*home,tie,(1-tie)*(1-home)]
            p,context = ratings.issue(day,a,b,base_thresholds(reference))
            forecast = (np.asarray(base)+p)/2 if pool else p
            yield day,season,y,[base,forecast],int(np.max(abs(forecast-base))>1e-12)
            factors.extend(ratings.factors(context,y))
        pending.append((day+timedelta(days=delay),factors))


if __name__=="__main__":
    folder = Path(sys.argv[1])
    games,_ = nfl.load(folder/"nfl.csv")
    neutral = {(d,h,a) for _,d,h,a,n,_ in games if n}
    result = {}
    for static in (False,True):
        for pool in (False,True):
            name = ("half_" if pool else "")+("static_rating" if static else "rating")
            result[name] = run(folder,partial(forecasts,pool=pool,static=static,neutral=neutral),name,4)
    print(json.dumps(result,indent=2))
