"""Paired NRL replay of a regularized prior scoring-margin model."""
import csv
import json
import sys
from collections import defaultdict
from itertools import groupby
from pathlib import Path

import numpy as np
from scipy.special import expit
from massey import Margins,gap
from nov27_sports import rugby,nrl
from replay import score_arrays
from nov27_sensitivity import blocks

def run(path):
    baseline = {}
    rugby(path,lambda d,h,a,y,p:baseline.update({(d,h,a):p}))
    games = nrl.load_matches(path)
    keys = {(d.isoformat(),h,a) for d,h,a,_ in games}
    margins = {}
    with path.open(encoding="utf-8-sig",newline="") as f:
        for r in csv.DictReader(f):
            key = (r["date"],r["home_team"],r["away_team"])
            if r["competition"] in {"NRL","NRL Premiership"} and key in keys:
                assert key not in margins
                margins[key]=int(r["home_team_score"])-int(r["away_team_score"])
    assert len(margins)==len(games)
    graph,years = Margins(),defaultdict(list)
    for day,group in groupby(games,key=lambda r:r[0]):
        batch = list(group)
        rating = graph.solve(day,6) if day.year>=nrl.FIRST_TEST_YEAR else {}
        for _,h,a,y in batch:
            key=(day,h,a)
            if key in baseline:
                base=baseline[key]
                d=gap(rating,h,a)
                chance=base[0]/(1-base[1]) if d is None else expit(.10*(2.5+d))
                p=np.array([(1-base[1])*chance,base[1],(1-base[1])*(1-chance)])
                years[day.year].append(([base,p,(base+p)/2],y,day.isocalendar()[:2],d is None))
        for _,h,a,y in batch:
            margin=margins[day.isoformat(),h,a]
            assert 1-int(np.sign(margin))==y
            graph.add(day,h,a,margin-2.5)
    report={}
    for year,rows in years.items():
        p,y,w,fallback=zip(*rows)
        p,y=np.array(p),np.array(y)
        names=["home_elo","point_margin","equal_pool"]
        report[year]=dict(fallback=sum(fallback),metrics=score_arrays(p,y,w,names,6),
            intervals={name:blocks(p[:,[0,i]],y,w,6) for i,name in enumerate(names) if i})
    return report

if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2))
