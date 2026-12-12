import unittest
import numpy as np
from pace_pressure import pressure
from sampling_accuracy import estimates


class TestPacePressure(unittest.TestCase):
    def test_only_faster_rivals_to_inside_contribute(self):
        np.testing.assert_allclose(pressure(np.array([3,1,2]),np.array([.2,.5,.1])),[-.15,0.,-.2])

    def test_equal_field_importance_weights_and_totals(self):
        p, ess = estimates(np.ones(9),np.random.default_rng(73))
        np.testing.assert_allclose(p[-1],p[0])
        np.testing.assert_allclose(p.sum(axis=1),4.)
        self.assertAlmostEqual(ess,256.)
