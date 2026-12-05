import unittest
import numpy as np
from scipy.stats import poisson
from count_updates import K,cmp_mass,outcomes

class CountLaws(unittest.TestCase):
    def test_poisson_limit_and_tail(self):
        mu = np.array([[.15,4.],[2.,1.2]])
        mass,tail = cmp_mass(mu,1.)
        np.testing.assert_allclose(mass,poisson.pmf(K,mu[...,None]),atol=1e-12)
        self.assertLess(tail,1e-12)
        np.testing.assert_allclose(outcomes(mass[0]),outcomes(mass[0,::-1])[::-1],atol=1e-12)

    def test_ordered_variances_at_fixed_mean(self):
        mu = np.array([.15,1.5,4.])
        variances = []
        for nu in [.8,1.,1.2]:
            mass,_ = cmp_mass(mu,nu)
            np.testing.assert_allclose(mass@K,mu,atol=1e-10,rtol=0)
            variances.append((mass*(K-mu[:,None])**2).sum(axis=1))
        self.assertTrue((np.diff(variances,axis=0)<0).all())
