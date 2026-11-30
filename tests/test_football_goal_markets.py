import unittest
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
