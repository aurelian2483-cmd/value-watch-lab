"""NFL: prior point margin beyond fixed venue advantage, with two-day result release."""
import json
import sys
from collections import deque
from datetime import timedelta
from itertools import groupby
from pathlib import Path

import numpy as np
from scipy.special import expit
from replay_nfl import load, run, score_arrays
from nov27_sensitivity import blocks
from massey import Margins, gap

def analyze(path, earlier=False):
    first,last,start = (2003,2011,2008) if earlier else (2012,2020,2017)
    games,_ = load(path,first_year=first,last_year=last,first_scored=start)
    graph,pending,margins = Margins(),deque(),{}
    for day,cohort in groupby(games,key=lambda r:r[1]):
        while pending and pending[0][0]+timedelta(days=2)<=day:
            earlier,batch = pending.popleft()
            for _,_,h,a,neutral,diff in batch:
                graph.add(earlier,h,a,diff-2.5*(1-neutral))
        batch = list(cohort)
        ratings = graph.solve(day,6)
        for _,_,h,a,neutral,_ in batch:
            d = gap(ratings,h,a)
            margins[day,h,a] = None if d is None else d+2.5*(1-neutral)
        pending.append((day,batch))
    seasons = iter(list(group) for yr,group in groupby(games,key=lambda r:r[0]) if yr>=start)
    def score(p,y,weeks,names,_):
        games = next(seasons)
        np.testing.assert_array_equal(y,[1-int(np.sign(r[5])) for r in games])
        base = p[:,0]
        d = [margins[r[1:4]] for r in games]
        home = np.array([expit(.12*v) if v is not None else b[0]/(1-b[1]) for v,b in zip(d,base)])
        tie = base[:,1]
        model = np.column_stack([(1-tie)*home,tie,(1-tie)*(1-home)])
        probs = np.stack([base,model,(model+base)/2],axis=1)
        return dict(fallback=d.count(None),metrics=score_arrays(probs,y,weeks,["home_elo","point_margin","equal_pool"],16),
                    intervals={name:blocks(probs[:,[0,i]],y,weeks,16) for i,name in [(1,"point_margin"),(2,"equal_pool")]})
    return run(games,first_scored=start,scorer=score)

if __name__=="__main__":
    print(json.dumps(dict(development=analyze(Path(sys.argv[1])),earlier_transport=analyze(Path(sys.argv[1]),True)),indent=2))
