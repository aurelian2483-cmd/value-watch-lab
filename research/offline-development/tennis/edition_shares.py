"""Forecast the distribution of observed men's player-edition first-four service shares."""
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from scipy.stats import beta, triang
from deuce_returns import files, parse

GRID = np.arange(1,100)/100
NAMES = ["historical_empirical", "boundary_beta", "boundary_triangular"]


def observations(folder, year):
    prefix = str(year)+"-wimbledon-"
    matches = {r["match_id"]:r for r in files(folder, prefix+"matches.csv")}
    groups = defaultdict(list)
    for r in files(folder, prefix+"points.csv"):
        match = r["match_id"]
        if match.split("-")[-1].startswith("1") and r["PointNumber"] != "0":
            groups[(match,r["SetNo"],r["GameNo"])].append(r)
    totals = defaultdict(lambda: np.zeros(2))
    audit = Counter()
    for (match, _, _), game in groups.items():
        reason, _ = parse(game)
        audit[reason] += 1
        if reason in ("no_deuce","observed_deuce"):
            server = game[0]["PointServer"]
            name = matches[match]["player"+server].strip()
            assert name and all(r["PointServer"]==server for r in game[:4])
            totals[name] += [sum(r["PointWinner"]==server for r in game[:4]), 4]
    return np.array([w/n for w,n in totals.values()]), audit


def predictions(past):
    interior = past[(past>0)&(past<1)]
    mu, var = interior.mean(), interior.var()
    concentration = mu*(1-mu)/var-1
    assert concentration > 0
    # Fixed support, triangular mode matched to the earlier interior mean when feasible.
    mode = np.clip(3*mu-1,0,1)
    cdfs = [beta.cdf(GRID,mu*concentration,(1-mu)*concentration),triang.cdf(GRID,mode)]
    left, right = [(np.sum(past==v)+.5)/(len(past)+1.5) for v in (0,1)]
    return np.stack([np.mean(past[:,None]<=GRID,axis=0)]+[left+(1-left-right)*cdf for cdf in cdfs])


def replay(folder):
    past = []
    out = {}
    for year in range(2011,2015):
        obs, audit = observations(folder,year)
        record = dict(players=len(obs), training_players=len(past), observed_endpoints=[int(np.sum(obs==i)) for i in (0,1)], games=audit)
        if past:
            pred = predictions(np.array(past))
            actual = obs[:,None] <= GRID
            loss = np.mean((actual[:,None,:]-pred)**2,axis=2)
            rng = np.random.default_rng(2121+year)
            ix = rng.integers(len(obs),size=(20000,len(obs)))
            record.update(metrics={}, paired={})
            for k,name in enumerate(NAMES):
                record["metrics"][name] = dict(mean_threshold_brier=loss[:,k].mean(),
                    cdf_bias_at_50_60_70=(pred[k]-actual.mean(axis=0))[[49,59,69]].tolist())
                if k:
                    diff = loss[:,0]-loss[:,k]
                    record["paired"][name] = dict(mean_advantage=diff.mean(),
                        player_resample_interval=np.quantile(diff[ix].mean(axis=1),[.025/6,1-.025/6]).tolist())
        out[year] = record
        past.extend(obs)
    return out


if __name__=="__main__":
    print(json.dumps(replay(Path(sys.argv[1])),indent=2,allow_nan=False))
