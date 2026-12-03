import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

from horse_frozen_rules import evaluate
from horse_model_pipeline import MODEL, PARAMETERS, sha


def seal(record):
    record.pop('record_sha256', None)
    record['record_sha256'] = sha(record)
    return record


def fixture():
    identity = {
        'race_id': '123', 'racecourse': 'Kempton',
        'source': 'https://www.sportinglife.com/racing/racecards/test/racecard/123/test',
        'startUTC': '2026-11-29T15:00:00Z', 'publication_gate': 'BLOCKED',
        'research_only': True, 'model_validation': 'UNVALIDATED', 'challenge_eligible': 0,
    }
    forecast = seal({
        **identity, 'model': MODEL, 'parameters': PARAMETERS,
        'generated_at_utc': '2026-11-29T14:00:00Z',
        'runners': [
            {'horse_id': horse, 'model_probability': probability, 'form_features': {
                'history': [{'finish_percentile': probability, 'recency_weight': .8}],
            }}
            for horse, probability in [('1', .502), ('2', .498)]
        ],
    })
    quote = seal({
        **identity, 'kind': 'HORSE_SOURCE_MARKET_CAPTURE', 'publisher': 'Sporting Life',
        'bookmaker': 'Sky Bet', 'executable_verified': False,
        'bookmaker_race_id': '456', 'bookmaker_market_id': '930.789',
        'source_sha256': 'b' * 64, 'active_runner_ids': ['1', '2'],
        'observed_at_utc': '2026-11-29T13:50:00Z',
        'quotes': [{'horse_id': '1', 'decimal': 3.0}, {'horse_id': '2', 'decimal': 1.5}],
    })
    return forecast, quote


class FourRuleMarketAdmission(unittest.TestCase):
    def test_linked_hash_and_complete_market_are_eligible(self):
        forecast, quote = fixture()
        result = evaluate(forecast, quote)
        self.assertEqual(result['quote_status'], 'ELIGIBLE')
        self.assertEqual(result['quote_sha256'], quote['record_sha256'])
        self.assertEqual(result['rules']['A']['pick'], '1')
        self.assertEqual(result['rules']['B']['basis'], 'BLEND')
        self.assertEqual(result['rules']['C']['basis'], 'BLEND')
        self.assertEqual(result['rules']['D']['pick'], '2')

    def test_rehashed_quote_cannot_change_event_or_lose_provenance(self):
        cases = (
            ('racecourse', 'Lingfield', 'QUOTE_IDENTITY_MISMATCH'),
            ('source', 'https://example.test/another-card', 'QUOTE_IDENTITY_MISMATCH'),
            ('source_sha256', 'G' * 64, 'QUOTE_PROVENANCE_INCOMPLETE'),
            ('source_sha256', None, 'QUOTE_PROVENANCE_INCOMPLETE'),
            ('source_sha256', int('1' * 64), 'QUOTE_PROVENANCE_INCOMPLETE'),
            ('bookmaker_race_id', '', 'QUOTE_PROVENANCE_INCOMPLETE'),
            ('bookmaker_market_id', '  ', 'QUOTE_PROVENANCE_INCOMPLETE'),
        )
        for field, value, status in cases:
            with self.subTest(field=field, value=value):
                forecast, quote = fixture()
                quote[field] = value
                result = evaluate(forecast, seal(quote))
                self.assertEqual(result['quote_status'], status)
                self.assertIsNone(result['quote_sha256'])
                self.assertEqual(result['rules']['A'], evaluate(forecast)['rules']['A'])
                self.assertEqual(result['rules']['B']['basis'], 'ORIGINAL_FALLBACK')
                self.assertEqual(result['rules']['C']['basis'], 'ORIGINAL_FALLBACK')
                self.assertIsNone(result['rules']['D']['probabilities'])

    def test_off_window_and_changed_field_still_fail_closed(self):
        for fields, status in (
            ({'observed_at_utc': '2026-11-29T14:00:01Z'}, 'QUOTE_OUTSIDE_CAPTURE_WINDOW'),
            ({'active_runner_ids': ['1', '3']}, 'QUOTE_FIELD_MISMATCH'),
        ):
            with self.subTest(status=status):
                forecast, quote = fixture()
                result = evaluate(forecast, seal({**quote, **fields}))
                self.assertEqual(result['quote_status'], status)
                self.assertIsNone(result['rules']['D']['pick'])
