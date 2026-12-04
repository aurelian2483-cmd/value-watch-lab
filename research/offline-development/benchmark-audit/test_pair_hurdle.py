import unittest
from datetime import date, timedelta

import numpy as np
from scipy.stats import poisson

from goal_hurdle import forecasts
from pair_history import PairHistory


class ChronologyAndMass(unittest.TestCase):
    def test_result_release_reversal_and_expiry(self):
        h = PairHistory(42)
        d = date(2020, 1, 1)
        p = np.array([.45, .2, .35])
        h.advance(d)
        h.observe("a", "b", "a", p, 0)
        for age in (0, 41):
            h.advance(d + timedelta(days=age))
            probs, count = h.forecast("a", "b", "a", p)
            self.assertEqual(count, [0, 0])
            np.testing.assert_array_equal(probs[1], p)
        h.advance(d + timedelta(days=42))
        forward, counts = h.forecast("a", "b", "a", p)
        reverse, rev_counts = h.forecast("b", "a", "b", p[::-1])
        self.assertEqual(counts, [1, 1])
        self.assertEqual(rev_counts, [1, 0])
        self.assertGreater(forward[1][0], p[0])
        np.testing.assert_allclose(forward[1], reverse[1][::-1])
        np.testing.assert_array_equal(reverse[2], p[::-1])
        h.advance(d + timedelta(days=731))
        self.assertEqual(h.forecast("a", "b", "a", p)[1], [0, 0])

    def test_hurdle_vs_independent_joint_grid(self):
        rates = np.array([[.15, 4.], [2., 1.4], [4., .15]])
        offs = np.array([.42, -.3])
        _, altered, raw_z, z = forecasts(rates, offs)
        for row, means in enumerate(rates):
            mass = poisson.pmf(np.arange(45)[:, None], means)
            mass *= (1 - z[row]) / (1 - raw_z[row])
            mass[0] = z[row]
            joint = np.outer(*mass.T)
            np.testing.assert_allclose(altered[row], [np.tril(joint,-1).sum(), joint.trace(),
                np.triu(joint,1).sum()], rtol=0, atol=1e-12)
