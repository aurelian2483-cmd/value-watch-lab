"""Check private paper coverage for regulation football goal markets."""
import argparse
import csv
from datetime import datetime, timedelta, timezone
import json
import os
import re
import sys
from pathlib import Path

if __package__:
    from . import collect_current_odds as odds
    from .replay_btts import replay
else:
    import collect_current_odds as odds
    from replay_btts import replay

CollectionError = odds.CollectionError
MAX_AGE, MAX_USED, RESERVE = odds.MAX_AGE, odds.MAX_USED, odds.RESERVE
SPORTS, instant, quota, request_json = odds.SPORTS, odds.instant, odds.quota, odds.request_json

BOOKMAKERS = ('skybet', 'betfair_sb_uk')
ALTERNATE_BOOKMAKERS = (*BOOKMAKERS, 'paddypower', 'williamhill', 'unibet_uk')
CORNERS_MARKET = 'alternate_totals_corners'
TOTAL_LINES = {'totals': 2.5, 'alternate_totals': 2.5, CORNERS_MARKET: 9.5}
MARKETS = {'totals': {'Over', 'Under'}, 'btts': {'Yes', 'No'}}
FOOTBALL = tuple(sport for sport in SPORTS if sport.startswith('soccer_'))


def quote_status(books, bookmaker, market, checked, benchmark=None):
    matches = [book for book in books if isinstance(book, dict) and book.get('key') == bookmaker]
    if not matches:
        return 'bookmaker_missing'
    if len(matches) != 1 or not isinstance(matches[0].get('markets'), list):
        return 'invalid_bookmaker'
    book = matches[0]
    offers = [offer for offer in book['markets'] if isinstance(offer, dict) and offer.get('key') == market]
    if not offers:
        return 'market_missing'
    if len(offers) != 1 or not isinstance(offers[0].get('outcomes'), list):
        return 'invalid_market'
    offer = offers[0]
    observed = instant(offer.get('last_update', book.get('last_update')))
    if observed is None or observed > checked or (checked - observed).total_seconds() > MAX_AGE:
        return 'stale_or_invalid_timestamp'
    outcomes = [row for row in offer['outcomes'] if isinstance(row, dict)]
    if market in TOTAL_LINES:
        outcomes = [row for row in outcomes if row.get('point') == TOTAL_LINES[market]]
    if (len(outcomes) != 2 or {str(row.get('name')) for row in outcomes} != MARKETS['totals' if market in TOTAL_LINES else market]
            or any(type(row.get('price')) not in (int, float) or not 1 < row['price'] <= 10000
                   for row in outcomes)
            or (market == 'btts' and any('point' in row for row in outcomes))):
        return 'incomplete_or_invalid_prices'
    if benchmark is not None:
        implied = {row['name']: 1 / row['price'] for row in outcomes}
        target = 'Yes' if market == 'btts' else 'Over'
        benchmark[bookmaker] = {
            'observed_at_utc': observed.isoformat(),
            f'probability_{target.lower()}': implied[target] / sum(implied.values()),
        }
    return 'complete'


def check(key, sport, event_id, home, away, kickoff, request=request_json,
          clock=lambda: datetime.now(timezone.utc), *, alternate=False, corners=False):
    start = instant(kickoff)
    if (sport not in FOOTBALL or re.fullmatch(r'[a-z0-9]{16,64}', event_id) is None
            or not home.strip() or not away.strip() or home == away or start is None or start <= clock()):
        raise CollectionError('Invalid or already started football fixture.')
    _, headers, _ = request(f'/{sport}/events', {}, key)
    used, remaining, cost = quota(headers)
    books = ALTERNATE_BOOKMAKERS if alternate or corners else BOOKMAKERS
    markets = (CORNERS_MARKET,) if corners else ('alternate_totals',) if alternate else tuple(MARKETS)
    budget = len(markets)
    if cost or used + budget > MAX_USED or remaining - budget < RESERVE:
        raise CollectionError('Insufficient quota for both markets.')
    event, headers, _ = request(f'/{sport}/events/{event_id}/odds', {
        'bookmakers': ','.join(books), 'markets': ','.join(markets),
        'oddsFormat': 'decimal', 'dateFormat': 'iso',
    }, key)
    checked = clock()
    new_used, new_remaining, cost = quota(headers)
    if cost > budget or new_used - used != cost or remaining - new_remaining != cost:
        raise CollectionError('Unexpected provider quota movement.')
    if (not isinstance(event, dict)
            or (event.get('sport_key'), event.get('id'), event.get('home_team'), event.get('away_team'),
                instant(event.get('commence_time'))) != (sport, event_id, home, away, start)
            or not isinstance(event.get('bookmakers'), list) or checked >= start):
        raise CollectionError('Provider reply does not match the requested upcoming fixture.')
    coverage = {}
    benchmark = {}
    for market in markets:
        statuses = {book: quote_status(event['bookmakers'], book, market, checked, benchmark if market in ('btts', 'alternate_totals', CORNERS_MARKET) else None) for book in books}
        coverage[market] = {
            'statuses': statuses,
            'source': next((book for book in books if statuses[book] == 'complete'), None),
        }
    return {'checked_at_utc': checked.isoformat(), 'credits': cost, 'coverage': coverage, ('corners_9_5_market_benchmarks' if corners else 'totals_2_5_market_benchmarks' if alternate else 'btts_market_benchmarks'): benchmark,
            'publication_gate': 'BLOCKED'}


def check_slate(key, limit, request=request_json, clock=lambda: datetime.now(timezone.utc), *, alternate=False, corners=False):
    if not 1 <= limit <= 5:
        raise CollectionError('The slate limit must be between one and five.')
    sport = 'soccer_epl'
    now = clock()
    events, headers, _ = request(f'/{sport}/events', {}, key)
    used, remaining, cost = quota(headers)
    if cost or not isinstance(events, list) or len(events) > odds.MAX_EVENTS:
        raise CollectionError('Unexpected fixture discovery response.')
    candidates = []
    for event in events:
        if not isinstance(event, dict) or event.get('sport_key') != sport:
            continue
        start = instant(event.get('commence_time'))
        identity = event.get('id')
        home, away = event.get('home_team'), event.get('away_team')
        if (start is not None and now < start <= now + timedelta(days=7)
                and isinstance(identity, str) and re.fullmatch(r'[a-z0-9]{16,64}', identity)
                and all(isinstance(team, str) and team.strip() for team in (home, away))
                and home != away):
            candidates.append((start, identity, home, away, event['commence_time']))
    counts = odds.Counter(row[1] for row in candidates)
    candidates = sorted(row for row in candidates if counts[row[1]] == 1)
    budgeted = min(limit, max(0, min(MAX_USED - used, remaining - RESERVE)) // (1 if alternate or corners else len(MARKETS)))
    reports = []
    for _, identity, home, away, kickoff in candidates[:budgeted]:
        report = {'event_id': identity, 'home': home, 'away': away, 'kickoff': kickoff}
        try:
            report.update(check(key, sport, identity, home, away, kickoff, request=request, clock=clock, alternate=alternate, corners=corners))
        except CollectionError as exc:
            report['error'] = str(exc)
            reports.append(report)
            break
        reports.append(report)
    league_totals = {}
    league_totals_error = None
    try:
        if not (alternate or corners) and reports and all('coverage' in report for report in reports):
            _, headers, _ = request(f'/{sport}/events', {}, key)
            used, remaining, cost = quota(headers)
            if cost == 0 and used < MAX_USED and remaining > RESERVE:
                batch, headers, _ = request(f'/{sport}/odds', {
                    'bookmakers': ','.join(BOOKMAKERS), 'markets': 'totals',
                    'oddsFormat': 'decimal', 'dateFormat': 'iso',
                }, key)
                checked = clock()
                updated, left, cost = quota(headers)
                if (cost > 1 or updated - used != cost or remaining - left != cost
                        or not isinstance(batch, list) or len(batch) > odds.MAX_EVENTS):
                    raise CollectionError('Unexpected league totals response or quota movement.')
                for report in reports:
                    matches = [row for row in batch if isinstance(row, dict)
                               and row.get('id') == report['event_id']]
                    match = matches[0] if len(matches) == 1 else {}
                    start = instant(report['kickoff'])
                    books = match.get('bookmakers')
                    exact = (match.get('sport_key'), match.get('home_team'), match.get('away_team'),
                             instant(match.get('commence_time'))) == (sport, report['home'], report['away'], start)
                    league_totals[report['event_id']] = {
                        book: quote_status(books, book, 'totals', checked)
                        if exact and checked < start and isinstance(books, list) else 'fixture_unavailable'
                        for book in BOOKMAKERS
                    }
    except CollectionError as exc:
        league_totals_error = str(exc)
    except Exception as exc:
        league_totals_error = f'Unexpected league endpoint error ({type(exc).__name__}).'
    return {
        'provider_fixtures_next_7_days': len(candidates),
        'duplicate_fixture_ids': sum(count > 1 for count in counts.values()),
        'sample_limit': limit,
        'fixtures_attempted': len(reports),
        'fixtures_checked': sum('coverage' in report for report in reports),
        'coverage': {
            market: {book: sum(report.get('coverage', {}).get(market, {}).get('source') == book
                               for report in reports) for book in (ALTERNATE_BOOKMAKERS if alternate or corners else BOOKMAKERS)}
            for market in ((CORNERS_MARKET,) if corners else ('alternate_totals',) if alternate else MARKETS)
        },
        'fixtures': reports,
        'league_endpoint_totals': league_totals,
        'league_endpoint_totals_error': league_totals_error,
        'publication_gate': 'BLOCKED',
    }


def totals_baseline(snapshot, checked):
    generated = instant(snapshot.get('generated_at_utc'))
    if generated is None or generated > checked:
        return None
    fixtures = {}
    for row in snapshot['results']:
        start = instant(row.get('kickoff_utc'))
        scores = row.get('score_home'), row.get('score_away')
        if (row.get('competition') == 'Premier League' and start is not None
                and start.date() < generated.date() and start.date() < checked.date()
                and all(type(score) is int and score >= 0 for score in scores)):
            identity = (start.date(), row['home'], row['away'])
            fixtures.setdefault(identity, set()).add(scores)
    finals = [next(iter(scores)) for scores in fixtures.values() if len(scores) == 1]
    if len(finals) < 30:
        return None
    return {
        'model_version': 'rolling-pl-over-2.5-v1',
        'results_snapshot_utc': snapshot['generated_at_utc'],
        'prior_matches': len(finals),
        'probability_over': (1 + sum(home + away >= 3 for home, away in finals)) / (len(finals) + 2),
    }


def corners_baseline(file, checked):
    season_year = checked.year if checked.month >= 7 else checked.year - 1
    counts = {}
    with file.open(encoding='utf-8-sig', newline='') as source:
        for row in csv.DictReader(source):
            if row.get('Div') != 'E0':
                continue
            try:
                date = datetime.strptime(row['Date'], '%d/%m/%Y').date()
                home, away = int(row['HC']), int(row['AC'])
            except (KeyError, TypeError, ValueError):
                continue
            if date < datetime(season_year, 7, 1).date() or date >= checked.date() or min(home, away) < 0:
                continue
            counts.setdefault((date, row['HomeTeam'], row['AwayTeam']), set()).add((home, away))
    totals = [sum(next(iter(values))) for values in counts.values() if len(values) == 1]
    if len(totals) < 30:
        return None
    return {'model_version': 'rolling-pl-over-9.5-v1', 'prior_matches': len(totals),
            'probability_over': (1 + sum(total >= 10 for total in totals)) / (len(totals) + 2),
            'source_sha256': odds.hashlib.sha256(file.read_bytes()).hexdigest()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--slate', type=int, metavar='LIMIT', help='Sample up to five upcoming Premier League fixtures')
    parser.add_argument('sport', choices=FOOTBALL, nargs='?')
    parser.add_argument('event_id', nargs='?')
    parser.add_argument('home', nargs='?')
    parser.add_argument('away', nargs='?')
    parser.add_argument('kickoff', nargs='?')
    probes = parser.add_mutually_exclusive_group()
    probes.add_argument('--corners', action='store_true', help='Probe exact 9.5 full-match corners')
    probes.add_argument('--alternate-totals', action='store_true', help='Probe alternate totals at additional UK books')
    parser.add_argument('--corners-history', type=Path)
    args = parser.parse_args()
    corners_history = args.corners_history
    del args.corners_history
    corners = args.corners
    del args.corners
    alternate = args.alternate_totals
    del args.alternate_totals
    limit = args.slate
    del args.slate
    if limit is not None and any(vars(args).values()) or limit is None and not all(vars(args).values()):
        parser.error('Supply --slate LIMIT or all five fixture arguments.')
    key = os.environ.get('THE_ODDS_API_KEY')
    if not key:
        print('THE_ODDS_API_KEY is unavailable. No provider requests were made.', file=sys.stderr)
        return 2
    try:
        options = {'corners': True} if corners else {'alternate': True} if alternate else {}
        report = check_slate(key, limit, **options) if limit is not None else check(key, **vars(args), **options)
        if limit is not None and corners and corners_history:
            for fixture in report['fixtures']:
                if 'coverage' not in fixture:
                    continue
                baseline = corners_baseline(corners_history, datetime.fromisoformat(fixture['checked_at_utc']))
                fixture['corners_9_5_paper_trial'] = {
                    'market': 'REGULATION_TIME_TOTAL_CORNERS_9_5', 'baseline': baseline,
                    'status': ('ready' if baseline and fixture['corners_9_5_market_benchmarks']
                               else 'missing_baseline_or_market'),
                }
        if limit is not None and not corners:
            snapshot_path = Path(__file__).resolve().parents[1] / 'historical-reliability-data.json'
            snapshot = json.loads(snapshot_path.read_text())
            aliases = {'Coventry City': 'Coventry', 'Hull City': 'Hull', 'Ipswich Town': 'Ipswich',
                       'Leeds United': 'Leeds', 'Manchester City': 'Man City',
                       'Manchester United': 'Man Utd', 'Newcastle United': 'Newcastle',
                       'Nottingham Forest': "Nott'm Forest", 'Tottenham Hotspur': 'Spurs',
                       'Brighton and Hove Albion': 'Brighton'}
            generated = instant(snapshot.get('generated_at_utc'))
            for fixture in report['fixtures']:
                if 'coverage' not in fixture:
                    continue
                checked = datetime.fromisoformat(fixture['checked_at_utc'])
                if alternate:
                    baseline = totals_baseline(snapshot, checked)
                    fixture['totals_2_5_paper_trial'] = {
                        'market': 'REGULATION_TIME_TOTAL_GOALS_2_5',
                        'baseline': baseline,
                        'status': ('ready' if baseline and fixture['totals_2_5_market_benchmarks']
                                   else 'missing_baseline_or_market'),
                    }
                    continue
                teams = [aliases.get(fixture[side], fixture[side]) for side in ('home', 'away')]
                # Date-only results need a full day before admission to the forward trial.
                date_cutoff = min(checked.date(), instant(fixture['kickoff']).date())
                estimates = (replay(snapshot, (date_cutoff.isoformat(), *teams))
                             if generated and generated <= checked else None)
                fixture['btts_paper_trial'] = {
                    'model_version': 'venue-poisson-v1',
                    'results_snapshot_utc': snapshot.get('generated_at_utc'),
                    'model_estimates': estimates,
                    'model_status': 'available' if estimates else 'snapshot_or_venue_history_unavailable',
                }
        serialized = json.dumps(report)
        if key in serialized:
            raise CollectionError('A response matched sensitive input. Report discarded.')
        print(serialized)
        if limit is not None and (not report['fixtures_checked'] or
                                  report['fixtures_checked'] != report['fixtures_attempted']):
            return 1
    except CollectionError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except Exception as exc:
        print(f'Coverage check failed ({type(exc).__name__}). No provider details were logged.', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
