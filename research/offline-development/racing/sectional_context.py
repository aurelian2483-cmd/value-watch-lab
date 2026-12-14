"""Estimate prior early position by distance, surface and going on preceding dates."""
from collections import defaultdict
from itertools import groupby

import numpy as np


def contexts(races, earlier):
    history = defaultdict(lambda:np.zeros(2))
    surface, going = {}, {}
    for day, cohort in groupby(races,key=lambda r:r[0]):
        pending = defaultdict(lambda:np.zeros(2))
        for _,rid,race,runners in cohort:
            pos = [r["position_sec1"] for r in runners]
            n = len(pos)
            valid = all(k.isdigit() for k in pos) and sorted(map(int,pos))==list(range(1,n+1))
            est = []
            for r,rank,prior in zip(runners,pos,earlier[rid][0]):
                key = (r["horse_id"],race["distance"],race["surface"])
                exact = (*key,race["going"])
                total,count = history[key]
                s = (total+5*prior)/(count+5)
                total_g,count_g = history[exact]
                g = (total_g+5*s)/(count_g+5)
                est.append([s,count,g,count_g])
                if valid:
                    change = [(n-int(rank))/(n-1)-.5,1]
                    for k in (key,exact):
                        pending[k] += change
            s,ns,g,ng = np.array(est).T
            surface[rid],going[rid] = (s,ns),(g,ng)
        for key,value in pending.items():
            history[key] += value
    return surface,going
