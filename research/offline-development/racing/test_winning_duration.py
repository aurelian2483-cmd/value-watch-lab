import unittest
import numpy as np
from scipy.integrate import quad
from scipy.stats import lognorm
from winning_duration import score


class DurationTests(unittest.TestCase):
    def test_scores_agree_with_independent_references(self):
        sample = np.array([60., 65., 70., 73., 90.])
        law = lognorm(s=np.std(np.log(sample)), scale=np.exp(np.mean(np.log(sample))))
        for y in [51., 70., 101.]:
            empirical, lognormal, *_ = score(sample,y)
            direct = np.abs(sample-y).mean()-.5*np.abs(sample[:,None]-sample).mean()
            self.assertAlmostEqual(empirical,direct)
            ref = quad(lambda x: law.cdf(x)**2,0,y)[0]+quad(lambda x: law.sf(x)**2,y,np.inf)[0]
            self.assertAlmostEqual(lognormal,ref)
