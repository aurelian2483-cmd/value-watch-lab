import unittest
import numpy as np
from scipy.stats import norminvgauss
from nig_margin import probability,mass,parameters,SHAPES


class MarginChecks(unittest.TestCase):
    def test_standardisation_and_quadrature(self):
        lo=np.array([-6.,-1.,0.,1.,4.])
        hi=lo+.71
        for s in SHAPES[1:]:
            a,b,_,mean,sd=parameters(s)
            law=norminvgauss(a,b)
            np.testing.assert_allclose([mean,sd],[law.mean(),law.std()])
            np.testing.assert_allclose(probability(lo,s),law.cdf(mean+sd*lo),atol=1e-10)
            np.testing.assert_allclose(mass(lo,hi,s),probability(hi,s)-probability(lo,s),atol=2e-13)
