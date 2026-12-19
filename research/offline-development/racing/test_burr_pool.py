import unittest
import numpy as np
from scipy.stats import burr12
from scipy.integrate import quad
from burr_duration import scoring,fit
from finish_pool import fit as pool_fit


class BurrPoolTests(unittest.TestCase):
    def test_crps_against_independent_integral(self):
        x=np.array([60.,61.,62.,63.,63.,64.,65.,68.])
        c,k,s=fit(x,(.25,1.,4.,16.))
        law=burr12(c,k,scale=s)
        for y in [50.,63.,73.]:
            value,covered,error=scoring(y,c,k,s)
            ref=quad(lambda t:law.cdf(t)**2,0,y)[0]+quad(lambda t:law.sf(t)**2,y,np.inf)[0]
            self.assertAlmostEqual(ref,value,places=8)
            self.assertAlmostEqual(error,abs(y-law.median()))
            self.assertEqual(covered,float(.1<=law.cdf(y)<=.9))

    def test_no_signal_retains_baseline(self):
        w=pool_fit([(np.array([[.5,.5],[.7,.7]]),np.ones(2))])
        self.assertEqual(w,0.)
