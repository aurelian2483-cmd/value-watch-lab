import unittest
import numpy as np
from scipy.stats import loggamma
from loggamma_margin import probability,mass,REFLECT,SHAPES


class LogGammaTests(unittest.TestCase):
    def test_standardized_interval(self):
        lo=np.array([-4.,-1.,0.,1.,4.])
        for shape in SHAPES[1:]:
            side,k=shape.split("_")
            law=loggamma(float(k))
            sign=1 if side=="left" else -1
            q=law.mean()+sign*law.std()*lo
            ref=law.cdf(q) if sign==1 else law.sf(q)
            np.testing.assert_allclose(probability(lo,shape),ref)
            summed=probability(lo,shape)+mass(lo,lo+.4,shape)+probability(-lo-.4,REFLECT[shape])
            np.testing.assert_allclose(summed,1,atol=1e-12,rtol=0)
