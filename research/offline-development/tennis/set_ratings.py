"""Set-level Elo, best-of format and equal probability pool; ATP development only."""
import csv
import json
import sys
from collections import Counter, defaultdict, deque
from datetime import timedelta
from itertools import groupby
from math import comb
from pathlib import Path
from replay import HERE, SETS, load, metrics, predict, win_prob

def match_prob(p,target):
    return sum(comb(target-1+j,j)*p**target*(1-p)**j for j in range(target))

def run(folder):
    rows,coverage=load(folder)
    keys={r[1] for r in rows}
    details={}
    for file in json.loads((HERE/"sources.json").read_text()):
        with (folder/file).open(encoding="utf-8-sig",newline="") as f:
            for r in csv.DictReader(f):
                key=(r["tourney_id"],r["match_num"])
                if key not in keys: continue
                assert key not in details
                sets=[tuple(map(int,SETS.fullmatch(token).groups())) for token in r["score"].split()]
                details[key]=(int(r["best_of"])//2+1,len(sets),sum(i>j for i,j in sets))
    assert set(details)==keys
    baseline=predict(rows)
    ratings=defaultdict(float)
    pending=deque()
    output=defaultdict(list)
    for day,day_rows in groupby(rows,key=lambda r:r[0]):
        batch=list(day_rows)
        while pending and pending[0][0]+timedelta(days=42)<=day:
            changes=Counter()
            for _,event,_,w,l in pending.popleft()[1]:
                _,n,won=details[event]
                delta=12*(won-n*win_prob(ratings[w]-ratings[l]))
                changes[w]+=delta
                changes[l]-=delta
            for player,delta in changes.items(): ratings[player]+=delta
        if day.year>=2021:
            for _,event,_,w,l in batch:
                a,b=sorted([w,l])
                target=details[event][0]
                p=match_prob(win_prob(ratings[a]-ratings[b]),target)
                original=baseline[day.year][len(output[day.year])]
                assert original[:2]==(day,a==w)
                g=original[2][0]
                output[day.year].append((day,a==w,[g,p,(g+p)/2]))
        pending.append((day,batch))
    return {y:metrics(records,y,["global_match_elo","set_elo_best_of","half_pool"],8)
            for y,records in output.items()}

if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2))
