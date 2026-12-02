"""Predict match winners from prior game margins per completed set."""
import csv
import json
import sys
from collections import Counter, defaultdict, deque
from datetime import timedelta
from itertools import groupby
from pathlib import Path
from scipy.special import expit
from replay import HERE, SETS, load, metrics, predict

sys.path.insert(0,str(HERE.parent))
from massey import Margins, gap

def run(folder):
    matches,_ = load(folder)
    eligible = {r[1] for r in matches}
    margins = {}
    for file in json.loads((HERE/"sources.json").read_text()):
        with (folder/file).open(encoding="utf-8-sig",newline="") as f:
            for row in csv.DictReader(f):
                event = (row["tourney_id"],row["match_num"])
                if event in eligible:
                    sets = [SETS.fullmatch(s).groups() for s in row["score"].split()]
                    margins[event] = sum(int(a)-int(b) for a,b in sets)/len(sets)
    assert set(margins)==eligible
    reference = predict(matches)
    graph,pending = Margins(),deque()
    output,fallback = defaultdict(list),Counter()
    for day,cohort in groupby(matches,key=lambda r:r[0]):
        batch = list(cohort)
        while pending and pending[0][0]+timedelta(days=42)<=day:
            start,earlier = pending.popleft()
            for _,event,_,w,l in earlier:
                graph.add(start,w,l,margins[event])
        if day.year>=2021:
            ratings = graph.solve(day,6)
            for _,event,_,w,l in batch:
                a,b = sorted([w,l])
                original = reference[day.year][len(output[day.year])]
                assert original[:2]==(day,a==w)
                base = original[2][0]
                d = gap(ratings,a,b)
                fallback[day.year] += d is None
                p = base if d is None else expit(.6*d)
                output[day.year].append((day,a==w,[base,p,(base+p)/2]))
        pending.append((day,batch))
    return {y:dict(fallback=fallback[y],**metrics(rows,y,["match_elo","game_margin","equal_pool"],8))
            for y,rows in output.items()}

if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2))
