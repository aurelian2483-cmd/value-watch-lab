"""Forecast returns to deuce, conditional on reaching deuce, from earlier editions."""
import csv
import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
NAMES = ["fixed_point_062","prior_geometric","server_geometric","two_stage"]


def files(folder,name):
    data = (folder/name).read_bytes()
    assert hashlib.sha256(data).hexdigest()==json.loads((HERE/"wimbledon_point_sources.json").read_text())[name]
    return list(csv.DictReader(data.decode("utf-8-sig").splitlines()))


def parse(rows):
    servers = {r["PointServer"] for r in rows}
    if len(servers)>1:
        return "multiple_servers",None
    a,b = 0,0
    deuces = 0
    numbers = [r["PointNumber"] for r in rows]
    if not all(n.isdigit() for n in numbers) or [int(n) for n in numbers]!=list(range(int(numbers[0]),int(numbers[0])+len(rows))):
        return "point_sequence",None
    for i,r in enumerate(rows):
        if r["PointWinner"] not in ("1","2") or r["PointServer"] not in ("1","2"):
            return "point_code",None
        a += int(r["PointWinner"]=="1")
        b += int(r["PointWinner"]=="2")
        terminal = max(a,b)>=4 and abs(a-b)>=2
        if terminal!=(i==len(rows)-1) or r["GameWinner"]!=(str(1 if a>b else 2) if terminal else "0"):
            return "terminal_mismatch",None
        if terminal:
            continue
        if min(a,b)>=3:
            expected = ("40" if a<=b else "AD","40" if b<=a else "AD")
        else:
            expected = tuple(("0","15","30","40")[min(n,3)] for n in (a,b))
        if expected!=(r["P1Score"],r["P2Score"]):
            return "score_mismatch",None
        deuces += int(a==b and a>=3)
    return ("observed_deuce",deuces-1) if deuces else ("no_deuce",None)


def run(folder):
    by_player = defaultdict(lambda:np.zeros(2))
    # Counts of games, games returning once or more, and total returns.
    past = np.zeros(3)
    result = {}
    fixed = 2*.62*.38
    for year in range(2011,2015):
        prefix = str(year)+"-wimbledon-"
        matches = {r["match_id"]:r for r in files(folder,prefix+"matches.csv")}
        points = files(folder,prefix+"points.csv")
        rows = [r for r in points if r["match_id"].split("-")[-1].startswith("1")]
        groups = defaultdict(list)
        counts = Counter()
        for r in rows:
            if r["PointNumber"]=="0" and r["PointWinner"]=="0":
                counts["initial_marker_rows"]+=1
            else:
                groups[(r["match_id"],r["SetNo"],r["GameNo"])].append(r)
        changes = []
        class_scores = []
        clusters = defaultdict(lambda:np.zeros(1+len(NAMES)))
        games,first,total = past
        pooled = (total+20*fixed)/(total+games+20)
        first_q = (first+20*fixed)/(games+20)
        later_q = (total-first+20*fixed)/(total+20)
        for (match,_,_),g in groups.items():
            reason,k = parse(g)
            counts[reason]+=1
            if k is None:
                continue
            player = matches[match]["player"+g[0]["PointServer"]].strip().casefold()
            assert player
            n,returns = by_player[player]
            local = (returns+30*pooled)/(returns+n+30)
            q = np.array([fixed,pooled,local,first_q])
            q_later = np.array([fixed,pooled,local,later_q])
            log_mass = np.log1p(-q) if k==0 else np.log(q)+(k-1)*np.log(q_later)+np.log1p(-q_later)
            clusters[match] += [1,*(-log_mass)]
            class_scores.append([q-(k>0),(q-(k>0))**2,q/(1-q_later)-k])
            changes.append((player,k))
        if year>2011:
            a = np.array(list(clusters.values()))
            sums = a.sum(axis=0)
            draws = np.random.default_rng(year+1812).integers(len(a),size=(20000,len(a)))
            sample = a[draws].sum(axis=1)
            stats = np.mean(class_scores,axis=0)
            comparisons = {}
            for i,j in [(0,1),(0,2),(0,3),(1,2),(1,3)]:
                gains = 100*(1-sample[:,1+j]/sample[:,1+i])
                comparisons[NAMES[j]+"_vs_"+NAMES[i]] = dict(gain_pct=100*(1-sums[1+j]/sums[1+i]),
                    interval=np.quantile(gains,[.025/15,1-.025/15]).tolist())
            metrics = {name:dict(loss=sums[i+1]/sums[0],first_return_bias=stats[0,i],first_return_brier=stats[1,i],
                expected_minus_observed_returns=stats[2,i]) for i,name in enumerate(NAMES)}
        else:
            comparisons,metrics = {},{}
        result[year] = dict(counts=counts,matches_with_deuce=len(clusters),source_mens_matches=len({r["match_id"] for r in rows}),
            training_games=int(games),prior_return_probability=pooled,prior_first=first_q,prior_later=later_q,
            metrics=metrics,comparisons=comparisons)
        for player,k in changes:
            past += [1,int(k>0),k]
            by_player[player] += [1,k]
    return result


if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2))
