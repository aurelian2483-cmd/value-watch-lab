"""Six inspected EPL cohorts. Run with the directory of pinned JSON and CSV inputs."""
import csv
import hashlib
import json
import subprocess
import sys
import tempfile
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path

import numpy as np

from audit import BLOB, HERE, PIN, carried_elo, evaluate
from nov27_sensitivity import blocks, canonical
from replay import score_arrays
from paired_hac import compare, holm

NAMES = {"Brighton & Hove Albion": "Brighton", "Ipswich Town": "Ipswich",
         "Leeds United": "Leeds", "Leicester City": "Leicester", "Luton Town": "Luton",
         "Manchester City": "Man City", "Manchester United": "Man United",
         "Newcastle United": "Newcastle", "Norwich City": "Norwich",
         "Nottingham Forest": "Nott'm Forest", "Tottenham Hotspur": "Tottenham",
         "West Bromwich Albion": "West Brom", "West Ham United": "West Ham",
         "Wolverhampton Wanderers": "Wolves"}
GRID = [(3, 4), (3, 12), (7, 4), (7, 12)]
FAMILY = 54  # Five baseline and four incremental contrasts in each of six seasons.


def label(name):
    return NAMES.get(canonical(name), canonical(name))


def feature(history, day, lag, window):
    sample = [value for stamp, value in history if lag <= (day-stamp).days <= 365][-window:]
    return sum(sample)/(3+len(sample))


def matched_seasons(folder, core):
    pins = json.loads((HERE/"pins.json").read_text())
    receipts = json.loads((HERE/"opponent_strength_results.json").read_text())
    shot_pins = json.loads((HERE/"shot_window_pins.json").read_text())
    ratings = {}
    for season in sorted(receipts):
        raw = (folder/(season+".json")).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == pins[season+".json"]
        games = json.loads(raw)["matches"]
        for game in games:
            if isinstance(game["score"], list):
                game["score"] = {"ft":game["score"]}
        source = folder/(season+".csv")
        assert hashlib.sha256(source.read_bytes()).hexdigest() == shot_pins[source.name]
        with source.open(encoding="utf-8-sig",newline="") as stream:
            stats = {}
            for record in csv.DictReader(stream):
                stamp = datetime.strptime(record["Date"], "%d/%m/%Y").date()
                key = stamp, record["HomeTeam"], record["AwayTeam"]
                assert key not in stats
                stats[key] = record
        assert len(stats) == len(games) == 380
        elo, ratings = carried_elo(games, ratings)
        reference = evaluate(games, core)
        receipt = receipts[season]
        digest = hashlib.sha256("\n".join(r["id"] for r in reference).encode()).hexdigest()
        assert digest == receipt["fixture_sha256"] and len(reference) == receipt["n"]
        rows = {r["id"]:r for r in reference}
        yield season, games, stats, elo, rows, digest, receipt


def run(folder, core):
    history, report = defaultdict(list), {}
    for season, games, stats, elo, rows, digest, receipt in matched_seasons(folder, core):
        observations = []
        invalid = []
        for game in sorted(games,key=lambda g:g["date"]):
            stamp, home, away = game["date"],game["team1"],game["team2"]
            day = date.fromisoformat(stamp)
            key = "|".join((stamp,home,away))
            if key in rows:
                base = np.array(rows[key]["p"])
                blend = (base+elo[key])/2
                forecasts = [base,blend]
                for lag,window in GRID:
                    diff = feature(history[home],day,lag,window)-feature(history[away],day,lag,window)
                    tilted = blend*np.exp(.04*diff*np.array([1,0,-1]))
                    forecasts.append(tilted/tilted.sum())
                observations.append((forecasts,rows[key]["y"],day.isocalendar()[:2]))
            # Update only after forecasting. The explicit lag also excludes same-date history.
            record = stats.pop((day,label(home),label(away)))
            assert [int(record[k]) for k in ("FTHG","FTAG")] == game["score"]["ft"]
            hs,awayshots,on,awayon = (int(record[k]) for k in ("HS","AS","HST","AST"))
            if 0 <= on <= hs and 0 <= awayon <= awayshots:
                history[home].append((day,on-awayon))
                history[away].append((day,awayon-on))
            else:
                invalid.append(key)
        assert not stats
        forecasts,labels,weeks = zip(*observations)
        p,y = np.array(forecasts),np.array(labels)
        names = ["source_recent_form","blend"]+[f"lag{lag}_last{w}" for lag,w in GRID]
        metrics = score_arrays(p,y,weeks,names,FAMILY)
        assert abs(metrics[0]["loss"]-receipt["metrics"][0]["loss"]) < 1e-12
        contrasts = {}
        for i in range(1,len(names)):
            for j in range(min(i,2)):
                contrasts[names[i]+" versus "+names[j]] = dict(
                    gain_pct=100*(1-metrics[i]["loss"]/metrics[j]["loss"]),
                    interval=blocks(p[:,[j,i]],y,weeks,FAMILY))
        for i in range(1,len(names)):
            for j in range(min(i,2)):
                loss = -np.log(p[np.arange(len(y)),:,y])
                contrasts[names[i]+" versus "+names[j]]["weekly_hac"] = compare(loss[:,j]-loss[:,i],weeks)
        report[season] = dict(n=len(y),fixture_sha256=digest,invalid_shot_rows=invalid,
                              metrics=metrics,contrasts=contrasts)
    tests = [c["weekly_hac"] for season in report.values() for c in season["contrasts"].values()]
    assert len(tests) == FAMILY
    holm(tests)
    earlier = json.loads((HERE/"search_20261226.json").read_text())
    assert len(earlier) == 1626
    # Include even the repeated blend control in this conservative accounting.
    combined = earlier + [dict(test) for test in tests]
    holm(combined)
    for test, adjusted in zip(tests,combined[len(earlier):]):
        test["recoverable_family_size"] = len(combined)
        test["recoverable_family_holm_p"] = adjusted["holm_p"]
    return report


if __name__ == "__main__":
    source = subprocess.check_output(["git","-C",HERE,"show",PIN+":scripts/match_intelligence_backtest.cjs"])
    assert hashlib.sha1(b"blob "+str(len(source)).encode()+b"\0"+source).hexdigest() == BLOB
    with tempfile.TemporaryDirectory() as tmp:
        core = Path(tmp)/"pinned.cjs"
        core.write_bytes(source)
        print(json.dumps(run(Path(sys.argv[1]),core),indent=2,allow_nan=False))
