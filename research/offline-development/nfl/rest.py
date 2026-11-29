"""Test forecast-time days of rest on existing home and margin-weighted Elo."""
import json
import sys
from collections import defaultdict
from itertools import groupby
from pathlib import Path

import numpy as np

from replay_nfl import load, run, score_arrays
from nov27_sensitivity import blocks

COMPARISONS = 16

def offsets(games):
    by_year = defaultdict(list)
    for year, season in groupby(games, key=lambda r: r[0]):
        last = {}
        for day, cohort in groupby(season, key=lambda r: r[1]):
            played = set()
            for _, _, home, away, _, _ in cohort:
                difference = (last[away] - last[home]).days if home in last and away in last else 0
                by_year[year].append(10 * max(-3, min(3, difference)))
                played.update([home, away])
            last.update(dict.fromkeys(played, day))
    return by_year

def tilt(probabilities, bonus):
    home, tie, away = probabilities.T
    adjusted_odds = (home / away) * 10 ** (np.asarray(bonus) / 400)
    adjusted_away = (1 - tie) / (1 + adjusted_odds)
    return np.stack([1 - tie - adjusted_away, tie, adjusted_away], axis=1)

def analyze(path):
    games, coverage = load(path)
    by_year = offsets(games)
    years = iter(sorted(year for year in by_year if year >= 2017))
    def score(p, y, weeks, names, unused):
        year = next(years)
        bonus = by_year[year]
        assert len(bonus) == len(y)
        home, margin = p[:, 0], p[:, 2]
        candidates = np.stack([home, tilt(home, bonus), margin, tilt(margin, bonus)], axis=1)
        assert np.all(candidates > 0) and np.allclose(candidates.sum(axis=2), 1)
        assert np.allclose(tilt(home, np.zeros(len(y))), home)
        methods = [names[0], "rest_home", names[2], "rest_margin"]
        return dict(
            with_unequal_rest=int(np.count_nonzero(bonus)),
            metrics=score_arrays(candidates, y, weeks, methods, COMPARISONS),
            paired_calendar_week_interval_pct={
                methods[i]+"_vs_"+methods[j]: blocks(candidates[:, [j,i]], y, weeks, COMPARISONS)
                for j,i in [(0,1),(0,2),(0,3),(2,3)]},
            incremental_margin=score_arrays(candidates[:,2:4],y,weeks,methods[2:4],COMPARISONS)[1])
    return dict(reconciliation=coverage,development=run(games, scorer=score))

if __name__ == "__main__":
    print(json.dumps(analyze(Path(sys.argv[1])), indent=2))
