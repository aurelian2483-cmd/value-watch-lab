"""ATP opponent-adjusted win/loss ratings with the existing 42-day release embargo."""
import json
import sys
from collections import defaultdict, deque
from datetime import timedelta
from itertools import groupby
from pathlib import Path
from scipy.special import expit
from replay import load, predict, metrics

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from colley import Colley, difference

def run(folder):
    rows,_ = load(folder)
    reference = predict(rows)
    graph,pending,output = Colley(),deque(),defaultdict(list)
    for day,cohort in groupby(rows,key=lambda r:r[0]):
        batch = list(cohort)
        while pending and pending[0][0]+timedelta(days=42)<=day:
            start,released = pending.popleft()
            for _,_,_,w,l in released:
                graph.record(start,w,l,1)
        if day.year>=2021:
            ratings = graph.ratings(day)
            for _,_,_,w,l in batch:
                a,b = sorted([w,l])
                baseline = reference[day.year][len(output[day.year])]
                assert baseline[:2]==(day,a==w)
                base = baseline[2][0]
                p = expit(4*difference(ratings,a,b))
                output[day.year].append((day,a==w,[base,p,(p+base)/2]))
        pending.append((day,batch))
    return {year:metrics(rows,year,["match_elo","colley","equal_pool"],8) for year,rows in output.items()}

if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2))
