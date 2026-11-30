"""Glicko-1 updates on released ATP tournament-start cohorts, ratings in Elo units."""
import json
import math
import sys
from collections import defaultdict, deque
from datetime import timedelta
from itertools import groupby
from pathlib import Path
from replay import load, metrics, predict, win_prob

Q = math.log(10)/400

def g(rd):
    return 1/math.sqrt(1+3*(Q*rd/math.pi)**2)

def state(ratings, player, day):
    rating,rd,previous = ratings.get(player,(0.,350.,day))
    return rating,min(350.,math.sqrt(rd**2 + 25*(day-previous).days))

def update(ratings, cohort, day):
    terms = defaultdict(list)
    for _,_,_,winner,loser in cohort:
        for a,b,score in [(winner,loser,1),(loser,winner,0)]:
            r,_ = state(ratings,a,day)
            s,rd = state(ratings,b,day)
            attenuation = g(rd)
            p = win_prob(attenuation*(r-s))
            terms[a].append((Q*attenuation*(score-p),(Q*attenuation)**2*p*(1-p)))
    for player,observations in terms.items():
        r,rd = state(ratings,player,day)
        variance = 1/(rd**-2 + sum(v for _,v in observations))
        ratings[player] = (r+variance*sum(delta for delta,_ in observations),math.sqrt(variance),day)

def run(folder):
    rows,_ = load(folder)
    baseline = predict(rows)
    pending,ratings,output = deque(),{},defaultdict(list)
    for day,cohort in groupby(rows,key=lambda row:row[0]):
        batch = list(cohort)
        while pending and pending[0][0]<=day:
            released,prior = pending.popleft()
            update(ratings,prior,released)
        if day.year>=2021:
            for _,_,_,w,l in batch:
                a,b = sorted([w,l])
                r,rd = state(ratings,a,day)
                s,sd = state(ratings,b,day)
                p = win_prob(g(math.hypot(rd,sd))*(r-s))
                old = baseline[day.year][len(output[day.year])]
                assert old[:2]==(day,a==w)
                ref = old[2][0]
                output[day.year].append((day,a==w,[ref,p,(ref+p)/2]))
        pending.append((day+timedelta(days=42),batch))
    return {year:metrics(sample,year,["match_elo","glicko","half_pool"],8) for year,sample in output.items()}

if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2))
