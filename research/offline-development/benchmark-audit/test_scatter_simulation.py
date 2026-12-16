import unittest
import numpy as np
from scipy.stats import skellam
from scatter_simulation import N_PATHS, correction, simulate


class ScatterTests(unittest.TestCase):
    def test_margin_classes_and_monte_carlo_accuracy(self):
        for home, away in [(4.,.15),(.15,4.),(1.2,1.2)]:
            observed = simulate(home,away,np.random.default_rng(1712))
            exact = np.array([skellam.sf(0,home,away),skellam.pmf(0,home,away),skellam.cdf(-1,home,away)])
            np.testing.assert_allclose(observed.sum(),1)
            self.assertTrue((abs(observed-exact)<5*np.sqrt(exact*(1-exact)/N_PATHS)).all())

    def test_held_out_batch_cannot_change_fitted_axis(self):
        rng = np.random.default_rng(42)
        train = rng.normal(size=(100,2))
        errors = rng.normal(size=(100,2))
        for robust in (True,False):
            first, params = correction(train[:1],train,errors,robust)
            batch, other = correction(train,train,errors,robust)
            self.assertEqual(params,other)
            np.testing.assert_allclose(first,batch[:1])
