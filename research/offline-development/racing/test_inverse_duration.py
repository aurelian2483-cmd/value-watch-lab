import unittest
import numpy as np
from scipy.integrate import quad
from scipy.stats import invgauss
from inverse_duration import inverse_score


class DurationChecks(unittest.TestCase):
    def test_quadrature_against_distribution_reference(self):
        sample=np.array([60.,62.,61.,59.,63.,64.])
        mu=sample.mean()
        shape=1/(np.mean(1/sample)-1/mu)
        law=invgauss(mu/shape,scale=shape)
        for y in [56.,61.,70.]:
            crps,coverage,err=inverse_score(sample,y)
            expected=quad(lambda t:law.cdf(t)**2,0,y)[0]+quad(lambda t:law.sf(t)**2,y,np.inf)[0]
            self.assertAlmostEqual(crps,expected,places=9)
            self.assertEqual(coverage,float(.1<=law.cdf(y)<=.9))
            self.assertAlmostEqual(err,abs(y-law.median()))
