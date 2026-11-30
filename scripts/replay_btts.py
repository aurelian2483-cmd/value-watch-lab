"""Chronological, score-only Premier League BTTS research replay."""
import argparse
from collections import Counter, defaultdict
from itertools import groupby
import json
from math import exp, log
from pathlib import Path


def predictions(league, home, away):
    if league['n'] < 30 or min(home['n'], away['n']) < 3:
        return None
    avg_h, avg_a = (league[k] / league['n'] for k in ('home', 'away'))
    if min(avg_h, avg_a) <= 0:
        return None

    def rate(goals, count, prior):
        return (goals + 5 * prior) / (count + 5)

    expected_h = rate(home['for'], home['n'], avg_h) * rate(away['against'], away['n'], avg_h) / avg_h
    expected_a = rate(away['for'], away['n'], avg_a) * rate(home['against'], home['n'], avg_a) / avg_a
    return {'league': (league['yes'] + 1) / (league['n'] + 2),
            'venue_poisson': (1 - exp(-expected_h)) * (1 - exp(-expected_a))}


def replay(snapshot, upcoming=None):
    fixtures = defaultdict(set)
    for row in snapshot['results']:
        if row['competition'] != 'Premier League':
            continue
        scores = row.get('score_home'), row.get('score_away')
        if all(type(score) is int and score >= 0 for score in scores):
            fixtures[row['kickoff_utc'][:10], row['home'], row['away']].add(scores)
    ordered = sorted((date, home, away, *next(iter(scores)))
                     for (date, home, away), scores in fixtures.items() if len(scores) == 1)
    home_form, away_form = defaultdict(Counter), defaultdict(Counter)
    league = Counter()
    errors = defaultdict(Counter)
    paired = Counter()
    scored = 0

    for date, group in groupby(ordered, key=lambda row: row[0]):
        if upcoming and date >= upcoming[0]:
            break
        day = list(group)
        for _, home, away, hg, ag in day:
            probabilities = predictions(league, home_form[home], away_form[away])
            if probabilities is None:
                continue
            actual = int(hg > 0 and ag > 0)
            correct = {}
            for name, p in probabilities.items():
                p = min(1 - 1e-12, max(1e-12, p))
                correct[name] = (p >= .5) == actual
                errors[name].update(wins=int(correct[name]), brier=(p-actual)**2,
                                    log_loss=-log(p if actual else 1-p))
            paired.update(gained=int(correct['venue_poisson'] and not correct['league']),
                          lost=int(correct['league'] and not correct['venue_poisson']))
            scored += 1
        for _, home, away, hg, ag in day:
            league.update(n=1, home=hg, away=ag, yes=int(hg > 0 and ag > 0))
            home_form[home].update(n=1, **{'for': hg, 'against': ag})
            away_form[away].update(n=1, **{'for': ag, 'against': hg})
    if upcoming:
        _, home, away = upcoming
        return predictions(league, home_form[home], away_form[away])
    return {'results_source': snapshot['source_verification'], 'fixtures': len(ordered),
            'conflicting_fixtures': sum(len(scores) > 1 for scores in fixtures.values()),
            'scored': scored, 'skipped': len(ordered) - scored, 'paired': dict(paired),
            'methods': {name: {'wins': values['wins'], 'brier': values['brier'] / scored,
                               'log_loss': values['log_loss'] / scored}
                        for name, values in errors.items()},
            'market_benchmark': 'UNMEASURABLE_NO_TIMESTAMPED_HISTORICAL_BTTS_PRICES'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('snapshot', type=Path, nargs='?', default=Path('historical-reliability-data.json'))
    print(json.dumps(replay(json.loads(parser.parse_args().snapshot.read_text())), indent=2))
