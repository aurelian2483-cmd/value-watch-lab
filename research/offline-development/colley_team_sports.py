"""Shared Colley ratings with NFL and NRL home and draw rules."""
import json
import sys
from collections import defaultdict, deque
from datetime import timedelta
from itertools import groupby
from pathlib import Path

import numpy as np
from scipy.special import expit
from colley import Colley, difference
from nfl import replay_nfl as nfl
from nov27_sensitivity import blocks
from nov27_sports import rugby, nrl
from replay import score_arrays

def home_chance(matches, delay, home_bonus):
    graph,pending,output = Colley(),deque(),{}
    for day,cohort in groupby(matches,key=lambda r:r[0]):
        batch = list(cohort)
        while pending and pending[0][0]+timedelta(days=delay)<=day:
            _,released = pending.popleft()
            for played,h,a,y,_ in released:
                graph.record(played,h,a,1-y)
        ratings = graph.ratings(day)
        for _,h,a,_,neutral in batch:
            key = (day,h,a)
            assert key not in output
            output[key] = expit(4*difference(ratings,h,a)+(1-neutral)*home_bonus*np.log(10)/400)
        pending.append((day,batch))
    return output

def evaluate(base, chance, labels, weeks, comparisons):
    tie = base[:,1]
    model = np.column_stack([(1-tie)*chance,tie,(1-tie)*(1-chance)])
    p = np.stack([base,model,(base+model)/2],axis=1)
    assert np.allclose(p.sum(axis=2),1) and np.all(p>0)
    names = ["home_elo","colley","equal_pool"]
    return dict(metrics=score_arrays(p,labels,weeks,names,comparisons),
        paired_blocks_pct={name:blocks(p[:,[0,i]],labels,weeks,comparisons)
                           for i,name in enumerate(names) if i})

def football_nfl(path):
    games,_ = nfl.load(path)
    matches = [(d,h,a,1-int(np.sign(diff)),neutral) for year,d,h,a,neutral,diff in games]
    chances = home_chance(matches,2,55)
    seasons = iter(list(group) for yr,group in groupby(games,key=lambda r:r[0]) if yr>=2017)
    def score(p,y,weeks,names,comparisons):
        batch = next(seasons)
        np.testing.assert_array_equal(y,[1-int(np.sign(r[5])) for r in batch])
        return evaluate(p[:,0],np.array([chances[(r[1],r[2],r[3])] for r in batch]),y,weeks,8)
    return nfl.run(games,scorer=score)

def rugby_nrl(path):
    samples = defaultdict(list)
    rugby(path,lambda d,h,a,y,p:samples[d.year].append((d,h,a,y,p)))
    matches = [(d,h,a,y,0) for d,h,a,y in nrl.load_matches(path)]
    chances = home_chance(matches,1,nrl.HOME_RATING_BONUS)
    report = {}
    for year,rows in samples.items():
        base = np.array([r[4] for r in rows])
        y = np.array([r[3] for r in rows])
        report[year] = evaluate(base,np.array([chances[r[:3]] for r in rows]),y,
                                [r[0].isocalendar()[:2] for r in rows],6)
    return report

if __name__=="__main__":
    folder = Path(sys.argv[1])
    print(json.dumps(dict(nfl=football_nfl(folder/"nfl.csv"),nrl=rugby_nrl(folder/"nrl.csv")),indent=2))
