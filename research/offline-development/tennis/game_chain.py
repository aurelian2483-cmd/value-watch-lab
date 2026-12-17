"""Absorbing advantage-game chain and aggregate service-game duration diagnostic."""
import csv
import json
import re
import sys
from collections import Counter,defaultdict,deque
from pathlib import Path
from datetime import timedelta

import numpy as np
from serve_game import HERE, hold, run

STATES = [(h,a) for h in range(4) for a in range(4)] + [(4,3),(3,4)]
INDEX = {state:i for i,state in enumerate(STATES)}


def chain(p):
    transient = np.zeros((len(STATES),len(STATES)))
    win = np.zeros(len(STATES))
    for i,(h,a) in enumerate(STATES):
        for nh,na,prob in [(h+1,a,p),(h,a+1,1-p)]:
            if nh>=4 and nh-na>=2:
                win[i] += prob
            elif na>=4 and na-nh>=2:
                continue
            else:
                state = (3,3) if nh==na==4 else (nh,na)
                transient[i,INDEX[state]] += prob
    sol = np.linalg.solve(np.eye(len(STATES))-transient,np.column_stack([win,np.ones(len(STATES))]))
    return sol[0]


def audit(folder):
    fields = {}
    for file in json.loads((HERE/"sources.json").read_text()):
        with (folder/file).open(newline="",encoding="utf-8-sig") as stream:
            for row in csv.DictReader(stream):
                key = (row["tourney_id"],row["match_num"])
                fields[key] = (row["score"],row["w_svpt"],row["l_svpt"],row["w_SvGms"],row["l_SvGms"])
    days,counts = defaultdict(lambda:defaultdict(lambda:np.zeros(6))),defaultdict(Counter)
    base_duration = chain(.62)[1]
    gaps = []
    pending = deque()
    released = np.zeros(2)
    def observe(day,key,first_won,p,q):
        while pending and pending[0][0]+timedelta(days=42)<=day:
            released[:] += pending.popleft()[1]
        prior_mean = released[0]/released[1] if released[1] else base_duration
        score,wp,lp,wg,lg = fields[key]
        counter = counts[day.year]
        counter["matches"] += 1
        # Conventional completed sets without a tie-break, to align points and service games.
        if not re.fullmatch(r"(?:[0-4]-6|6-[0-4]|5-7|7-5)(?: (?:[0-4]-6|6-[0-4]|5-7|7-5))+",score or ""):
            counter["score_format_excluded"] += 1
            return
        if not all(t.isdigit() and int(t)>0 for t in (wp,lp,wg,lg)):
            counter["missing_counts"] += 1
            return
        games = int(wg)+int(lg)
        if games!=sum(int(s) for s in re.findall(r"\d",score)):
            counter["inconsistent_counts"] += 1
            return
        pending.append((day,(int(wp)+int(lp),games)))
        if day.year<2021:
            return
        server = (p,q) if first_won else (q,p)
        counter["paired"] += 1
        week = day.isocalendar()[:2]
        for prob,points,ng in zip(server,map(int,(wp,lp)),map(int,(wg,lg))):
            chance,expected = chain(prob)
            gaps.append(abs(chance-hold(prob)))
            days[day.year][week] += [abs(points-ng*base_duration),abs(points-ng*expected),ng,points,abs(points-ng*prior_mean),ng*expected]
    replay = run(folder,observe=observe)
    result = {}
    for year,groups in days.items():
        a = np.array(list(groups.values()))
        summed = a.sum(axis=0)
        draws = np.random.default_rng(171217+year).integers(len(a),size=(20000,len(a)))
        sampled = a[draws].sum(axis=1)
        gains = 100*(1-sampled[:,1]/sampled[:,0])
        prior_gain = 100*(1-sampled[:,1]/sampled[:,4])
        result[year] = dict(coverage=counts[year],games=int(summed[2]),observed_points_per_game=summed[3]/summed[2],
            predicted_points_per_game=summed[5]/summed[2],
            fixed_absolute_error_per_game=summed[0]/summed[2],player_absolute_error_per_game=summed[1]/summed[2],
            improvement_pct=100*(1-summed[1]/summed[0]),adjusted_interval_pct=np.quantile(gains,[.025/8,1-.025/8]).tolist(),
            prior_empirical_error_per_game=summed[4]/summed[2],gain_vs_prior_mean_pct=100*(1-summed[1]/summed[4]),
            prior_mean_interval_pct=np.quantile(prior_gain,[.025/8,1-.025/8]).tolist(),
            match_hold_metrics=replay["development"][year]["models"]["prior_advantage_hold"])
    assert max(gaps)<1e-12
    return dict(max_hold_difference=max(gaps),years=result)


if __name__=="__main__":
    print(json.dumps(audit(Path(sys.argv[1])),indent=2))
