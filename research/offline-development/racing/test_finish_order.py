import unittest
import numpy as np
from scipy.integrate import quad
from scipy.stats import exponnorm
from finish_order import ranks
from exgaussian_duration import forecast


class OrderTests(unittest.TestCase):
    def test_equal_and_shifted_fields(self):
        for delay in [0.,.5]:
            for n in [5,10,16]:
                win,place=ranks(np.zeros(n),delay)
                np.testing.assert_allclose(win,1/n)
                np.testing.assert_allclose(place,4/n)
            x=np.array([1.,0.,.3,-.8,.7])
            a=np.array(ranks(x,delay))
            np.testing.assert_allclose(a,ranks(x+20,delay),atol=1e-12)
            self.assertTrue((a[:,0]>a[:,3]).all())

    def test_crps_with_positive_delay(self):
        x=np.array([60.,61.,61.,62.,63.,68.])
        sd=x.std()
        tau=min(.9*sd,np.cbrt(np.mean((x-x.mean())**3)/2))
        sigma=np.sqrt(sd**2-tau**2)
        law=exponnorm(tau/sigma,loc=x.mean()-tau,scale=sigma)
        for y in [58.,66.]:
            expected=quad(lambda t:law.cdf(t)**2,20,y)[0]+quad(lambda t:law.sf(t)**2,y,150)[0]
            self.assertAlmostEqual(forecast(x,y)[0],expected,places=9)
