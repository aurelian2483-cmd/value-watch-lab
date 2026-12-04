from contextlib import redirect_stdout
from io import StringIO
import json
import unittest
from unittest.mock import patch
from datetime import datetime, timezone

from scripts import check_football_goal_markets as goals


class GoalCoverageTest(unittest.TestCase):
    def test_stale_primary_uses_backup_and_requires_exact_line(self):
        checked = datetime(2026, 11, 30, 19, tzinfo=timezone.utc)
        kickoff = '2026-12-01T19:30:00Z'
        event_id = 'a' * 32
        event = dict(sport_key='soccer_epl', id=event_id, home_team='Home',
                     away_team='Away', commence_time=kickoff, bookmakers=[
            dict(key='skybet', last_update='2026-11-30T18:00:00Z', markets=[
                dict(key='btts', outcomes=[dict(name='Yes', price=2), dict(name='No', price=2)])]),
            dict(key='betfair_sb_uk', last_update='2026-11-30T18:55:00Z', markets=[
                dict(key='btts', outcomes=[dict(name='Yes', price=2), dict(name='No', price=2)]),
                dict(key='totals', outcomes=[dict(name='Over', point=3.5, price=2),
                                              dict(name='Under', point=3.5, price=2)])]),
        ])

        def request(path, params, key):
            cost = 0 if path.endswith('/events') else 2
            return event, {'x-requests-used': cost, 'x-requests-remaining': 50 - cost,
                           'x-requests-last': cost}, None

        report = goals.check('test', 'soccer_epl', event_id, 'Home', 'Away', kickoff,
                             request=request, clock=lambda: checked)
        self.assertEqual(report['coverage']['btts']['source'], 'betfair_sb_uk')
        self.assertEqual(report['coverage']['btts']['statuses']['skybet'], 'stale_or_invalid_timestamp')
        self.assertIsNone(report['coverage']['totals']['source'])
        with self.assertRaises(goals.CollectionError):
            goals.check('test', 'soccer_epl', event_id, 'Away', 'Home', kickoff,
                        request=request, clock=lambda: checked)

        def slate_request(path, params, key):
            if path.endswith('/events'):
                duplicates = [dict(event, id='b' * 32)] * 2
                return [event, *duplicates], {
                    'x-requests-used': 0, 'x-requests-remaining': 50, 'x-requests-last': 0,
                }, None
            if path == '/soccer_epl/odds':
                return [event], {'x-requests-used': 1, 'x-requests-remaining': 49,
                                 'x-requests-last': 1}, None
            return request(path, params, key)

        slate = goals.check_slate('test', 3, request=slate_request, clock=lambda: checked)
        self.assertEqual(slate['provider_fixtures_next_7_days'], 1)
        self.assertEqual(slate['duplicate_fixture_ids'], 1)
        self.assertEqual(slate['fixtures_checked'], 1)
        self.assertEqual(slate['coverage']['btts'], {'skybet': 0, 'betfair_sb_uk': 1})
        self.assertEqual(slate['league_endpoint_totals'][event_id]['betfair_sb_uk'],
                         'incomplete_or_invalid_prices')

    def test_slate_command_keeps_btts_when_totals_probe_fails(self):
        checked = datetime(2026, 11, 30, 20, tzinfo=timezone.utc)
        kickoff = '2026-12-01T20:00:00Z'
        event = {
            'sport_key': 'soccer_epl', 'id': 'a' * 32, 'home_team': 'Coventry City',
            'away_team': 'Ipswich Town', 'commence_time': kickoff,
            'bookmakers': [{
                'key': 'skybet', 'last_update': '2026-11-30T19:59:00Z',
                'markets': [{'key': 'btts', 'outcomes': [
                    {'name': 'Yes', 'price': 1.5}, {'name': 'No', 'price': 3.0},
                ]}],
            }],
        }

        def request(path, params, key):
            if path == '/soccer_epl/odds':
                raise goals.CollectionError('Provider HTTP status 503.')
            discovery = path.endswith('/events')
            cost = 0 if discovery else 1
            return ([event] if discovery else event), {
                'x-requests-used': cost, 'x-requests-remaining': 50 - cost, 'x-requests-last': cost,
            }, None

        # Keep the CLI's historical cutoff realistic without using the rotating live snapshot.
        snapshot = {
            'generated_at_utc': '2026-11-30T19:00:00Z',
            'results': [{
                'competition': 'Premier League',
                'kickoff_utc': f'2026-11-{1 + i // 2:02d}T15:00:00Z',
                'home': 'Coventry' if i % 2 == 0 else f'Host {i}',
                'away': 'Ipswich' if i % 2 else f'Visitor {i}',
                'score_home': 2,
                'score_away': 1,
            } for i in range(30)],
        }
        check_slate = goals.check_slate
        stdout = StringIO()
        with (
            patch.object(goals.Path, 'read_text', return_value=json.dumps(snapshot)),
            patch.object(goals.sys, 'argv', ['check_football_goal_markets.py', '--slate', '3']),
            patch.dict(goals.os.environ, {'THE_ODDS_API_KEY': 'mock-key-unpublished'}),
            patch.object(goals, 'check_slate', side_effect=lambda key, limit: check_slate(
                key, limit, request=request, clock=lambda: checked)),
            redirect_stdout(stdout),
        ):
            self.assertEqual(goals.main(), 0)
        report = json.loads(stdout.getvalue())
        self.assertEqual(report['league_endpoint_totals_error'], 'Provider HTTP status 503.')
        self.assertEqual(report['fixtures_checked'], 1)
        fixture = report['fixtures'][0]
        self.assertAlmostEqual(fixture['btts_market_benchmarks']['skybet']['probability_yes'], 2 / 3)
        self.assertEqual(fixture['btts_market_benchmarks']['skybet']['observed_at_utc'],
                         '2026-11-30T19:59:00+00:00')
        self.assertIsNotNone(fixture['btts_paper_trial']['model_estimates'])
        self.assertNotIn('mock-key-unpublished', stdout.getvalue())

    def test_alternate_totals_checks_exact_line_and_extra_bookmakers(self):
        checked = datetime(2026, 11, 30, 20, tzinfo=timezone.utc)
        event = {
            'sport_key': 'soccer_epl', 'id': 'a' * 32, 'home_team': 'Home',
            'away_team': 'Away', 'commence_time': '2026-12-01T20:00:00Z',
            'bookmakers': [{
                'key': 'paddypower',
                'markets': [{'key': 'alternate_totals', 'last_update': '2026-11-30T19:59:00Z',
                             'outcomes': [
                                 {'name': 'Over', 'point': 2.5, 'price': 2},
                                 {'name': 'Under', 'point': 2.5, 'price': 2},
                                 {'name': 'Under', 'point': 3.5, 'price': 2},
                             ]}],
            }],
        }

        def request(path, params, key):
            discovery = path.endswith('/events')
            cost = 0 if discovery else 1
            if not discovery:
                self.assertTrue(path.endswith('/events/' + event['id'] + '/odds'))
                self.assertEqual(params['markets'], 'alternate_totals')
                self.assertIn('paddypower', params['bookmakers'].split(','))
            return ([event] if discovery else event), {
                'x-requests-used': cost, 'x-requests-remaining': 50 - cost, 'x-requests-last': cost,
            }, None

        report = goals.check_slate('test', 3, request=request, clock=lambda: checked, alternate=True)
        self.assertEqual(report['coverage']['alternate_totals']['paddypower'], 1)
        self.assertEqual(report['fixtures'][0]['credits'], 1)
        self.assertEqual(report['fixtures'][0]['totals_2_5_market_benchmarks']['paddypower'], {
            'observed_at_utc': '2026-11-30T19:59:00+00:00', 'probability_over': 0.5,
        })
        event['bookmakers'][0]['markets'][0]['outcomes'].pop(1)
        report = goals.check_slate('test', 3, request=request, clock=lambda: checked, alternate=True)
        self.assertEqual(report['coverage']['alternate_totals']['paddypower'], 0)

    def test_corners_requires_both_sides_at_nine_and_a_half(self):
        checked = datetime(2026, 11, 30, 20, tzinfo=timezone.utc)
        outcomes = [
            {'name': 'Over', 'point': 9.5, 'price': 2},
            {'name': 'Under', 'point': 8.5, 'price': 2},
        ]
        books = [{'key': 'skybet', 'markets': [
            {'key': goals.CORNERS_MARKET, 'last_update': '2026-11-30T19:59:00Z',
             'outcomes': outcomes},
        ]}]
        self.assertEqual(goals.quote_status(books, 'skybet', goals.CORNERS_MARKET, checked),
                         'incomplete_or_invalid_prices')
        outcomes[1]['point'] = 9.5
        self.assertEqual(goals.quote_status(books, 'skybet', goals.CORNERS_MARKET, checked), 'complete')
