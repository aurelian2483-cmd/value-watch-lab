"""Paired development forecasts using the same opponent-credit walk across sports."""
import json
import sys
from collections import defaultdict,deque
from datetime import timedelta
from itertools import groupby
from pathlib import Path

import numpy as np
from scipy.special import expit
from nfl import replay_nfl as nfl
from tennis import replay as atp
from nov27_sports import rugby,nrl
from nov27_sensitivity import blocks
from replay import score_arrays
from rank_walk import RankWalk,gaps

HERE = Path(__file__).resolve().parent
NAMES = ["home_elo","single_step","pagerank","half_rank"]


def walk(matches,delay,graph_type=RankWalk):
    graph,pending = graph_type(),deque()
    for day,cohort in groupby(matches,key=lambda r:r[0]):
        batch = list(cohort)
        while pending and pending[0][0]+timedelta(days=delay)<=day:
            played,a,b,y,_ = pending.popleft()
            graph.add(played,a,b,1-y)
        ratings = graph.ratings(day)
        for row in batch:
            yield row,np.array(gaps(ratings,row[1],row[2]))
        pending.extend(batch)


def tennis(path,graph_type=RankWalk,model_names=NAMES):
    rows,_ = atp.load(path)
    ref = atp.predict(rows)
    samples = defaultdict(list)
    def matches():
        for day,_,_,winner,loser in rows:
            a,b = sorted((winner,loser))
            yield day,a,b,0 if a==winner else 2,0
    for (day,a,b,y,_),log_odds in walk(matches(),42,graph_type):
        if day.year>=2021:
            stamp,won,p = ref[day.year][len(samples[day.year])]
            assert (stamp,won)==(day,y==0)
            one,rank = expit(log_odds)
            samples[day.year].append((day,won,[p[0],one,rank,(rank+p[0])/2]))
    old = json.loads((HERE/"tennis/results.json").read_text())["development"]
    result = {}
    for year,group in samples.items():
        metrics = atp.metrics(group,year,["global_elo",*model_names[1:]],12)
        assert abs(metrics["models"]["global_elo"]["log_loss"]-old[str(year)]["models"]["global_elo"]["log_loss"])<1e-12
        result[year] = metrics
    return result


def team_score(p,y,weeks,odds,family,model_names=NAMES):
    tie = p[:,1]
    def dist(q):
        home = expit(q)
        return np.column_stack([(1-tie)*home,tie,(1-tie)*(1-home)])
    one,rank = [dist(x) for x in np.array(odds).T]
    predictions = np.stack([p,one,rank,(p+rank)/2],axis=1)
    scores = score_arrays(predictions,y,weeks,model_names,family)
    return dict(metrics=scores,intervals_pct={n:blocks(predictions[:,[0,i]],y,weeks,family) for i,n in enumerate(model_names) if i})


def gridiron(path,graph_type=RankWalk,model_names=NAMES):
    games,_ = nfl.load(path)
    matches = [(day,h,a,1-int(np.sign(diff)),neutral) for yr,day,h,a,neutral,diff in games]
    odds = {(d,h,a):g+(1-neutral)*55*np.log(10)/400 for (d,h,a,y,neutral),g in walk(matches,2,graph_type)}
    seasons = iter((yr,list(group)) for yr,group in groupby(games,key=lambda r:r[0]) if yr>=2017)
    old = json.loads((HERE/"nfl/results.json").read_text())["development"]
    report = {}
    def score(p,y,weeks,names,family):
        year,rows = next(seasons)
        np.testing.assert_array_equal(y,[1-int(np.sign(r[-1])) for r in rows])
        item = team_score(p[:,0],y,weeks,[odds[r[1:4]] for r in rows],12,model_names)
        assert abs(item["metrics"][0]["loss"]-old[str(year)]["models"][0]["loss"])<1e-12
        report[year] = item
    nfl.run(games,scorer=score)
    return report


def rugby_league(path,graph_type=RankWalk,model_names=NAMES):
    samples = defaultdict(list)
    reference = rugby(path,lambda d,h,a,y,p:samples[d.year].append((d,h,a,y,p)))
    matches = [(d,h,a,y,0) for d,h,a,y in nrl.load_matches(path)]
    odds = {(d,h,a):g+nrl.HOME_RATING_BONUS*np.log(10)/400 for (d,h,a,y,_),g in walk(matches,1,graph_type)}
    report = {}
    for yr,rows in samples.items():
        item = team_score(np.array([r[-1] for r in rows]),np.array([r[3] for r in rows]),
            [r[0].isocalendar()[:2] for r in rows],[odds[r[:3]] for r in rows],3*len(samples),model_names)
        assert abs(item["metrics"][0]["loss"]-reference[yr]["metrics"][0]["loss"])<1e-12
        report[yr] = item
    return report


if __name__=="__main__":
    folder = Path(sys.argv[1])
    if sys.argv[2:]==["--hits"]:
        from hits_rank import Hits
        method = (Hits,["home_elo","authority","balanced_hits","half_hits"])
    elif not sys.argv[2:]:
        method = ()
    else:
        raise ValueError("Expected INPUT [--hits]")
    print(json.dumps(dict(atp=tennis(folder/"tennis",*method),nfl=gridiron(folder/"nfl.csv",*method),
        nrl=rugby_league(folder/"nrl.csv",*method)),indent=2))
