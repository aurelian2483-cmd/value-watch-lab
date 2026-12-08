import unittest
from datetime import date, timedelta

import numpy as np
from finalist_ranking import RankedScores
from particle_alarm import ScoringAlarm, ScoringParticles, shifted_recent_form
from residual_changes import signals
from regime_form import Regime, MULTIPLIERS
from six_seasons import vector
from poisson_grid import FilterGrid
from alarm_sports import delayed


class TestDevelopmentReplay(unittest.TestCase):
    def test_score_ties_are_grouped(self):
        labels = np.array([True, False, True, False])
        weights = np.array([[1, 1, 1, 1], [1, 2, 3, 4]])
        ranks = RankedScores(labels, np.ones(4))
        np.testing.assert_allclose(ranks.metrics(weights), [[.5, .5], [.5, .4]])
        perfect = RankedScores(labels, labels.astype(int))
        np.testing.assert_allclose(perfect.metrics(weights), np.ones((2, 2)))

    def test_particles_and_grid_move_up_after_scoring(self):
        day = date(2020, 1, 1)
        for factory in (lambda: ScoringParticles(7), lambda: FilterGrid(193, "simpson")):
            updated, control = factory(), factory()
            a, b = updated.forecast("team", day, 1), control.forecast("team", day, 1)
            np.testing.assert_array_equal(a[0], b[0])
            updated.update("team", a[1], 5)
            control.update("team", b[1], 0)
            for model in (updated, control):
                with self.assertRaises(AssertionError):
                    model.forecast("team", day, 1)
            tomorrow = day + timedelta(days=1)
            first = updated.forecast("team", tomorrow, 1)[0]
            second = control.forecast("team", tomorrow, 1)[0]
            self.assertGreater((first-second) @ np.arange(len(first)), 0)

    def test_alarm_consumption_and_expiry(self):
        day = date(2020, 1, 1)
        alarm = ScoringAlarm()
        alarm.update("club", day, alarm.prior("club", day), 4.)
        stamp = day + timedelta(days=1)
        self.assertEqual(alarm.prior("club", stamp)[2], 1)
        self.assertEqual(alarm.prior("club", day + timedelta(days=181))[2], 0)
        alarm.update("club", stamp, alarm.prior("club", stamp), 0.)
        self.assertEqual(alarm.prior("club", stamp + timedelta(days=1))[2], 0)

    def test_zero_shift_is_recent_form_and_rank_shift_has_direction(self):
        rates = np.array([4., .25])
        np.testing.assert_allclose(shifted_recent_form(rates, np.zeros(2)), vector(*rates), atol=1e-14)
        np.testing.assert_array_equal(signals([0.] * 8 + [2.] * 8), [0, 0, 1])
        np.testing.assert_array_equal(signals([0.] * 4 + [-2.] * 4), [-1, -1, 0])

    def test_two_state_prefix_matches_enumeration(self):
        from itertools import product
        day = date(2020, 1, 1)
        model = Regime()
        counts = [1, 3, 0]
        stay = (1+2**(-7/90))/2
        for i, count in enumerate(counts):
            stamp = day + timedelta(days=7*i)
            prior = model.project("t", stamp)
            model.observe("t", stamp, prior, 1., count)
        paths = []
        for path in product((0, 1), repeat=len(counts)):
            weight = .5
            for i, (state, n) in enumerate(zip(path, counts)):
                mu = MULTIPLIERS[state]
                weight *= np.exp(-mu)*mu**n
                if i:
                    weight *= stay if path[i-1] == state else 1-stay
            paths.append((weight, path))
        posterior = sum(w for w, path in paths if path[-1]) / sum(w for w, path in paths)
        projected = model.project("t", day+timedelta(days=21))
        self.assertAlmostEqual(projected[0][1], posterior*stay + (1-posterior)*(1-stay))
        self.assertAlmostEqual(projected[1][1], stay if max(paths)[1][-1] else 1-stay)

    def test_sport_delay_and_same_date(self):
        first = date(2020, 1, 1)
        base = [.01, 0., .99]
        rows = [(first + timedelta(days=k), 2020, "a", b, 0, base)
                for k, b in [(0, "b"), (0, "c"), (1, "b"), (2, "b")]]
        observations = list(delayed(rows, 2))
        self.assertEqual([r[-1] for r in observations], [0, 0, 0, 2])
        self.assertGreater(observations[-1][3][1][0], base[0])


if __name__ == "__main__":
    unittest.main()
