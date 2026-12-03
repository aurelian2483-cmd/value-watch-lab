import unittest
import numpy as np
from ordinal_football import LINKS,prior,probabilities
from binary_recalibration import calibrate

class ProbabilityConstraints(unittest.TestCase):
    def test_ordered_links(self):
        neutral = []
        x = np.linspace(-10,10,101)
        for law in LINKS.values():
            p = probabilities(x,prior(law),law)
            self.assertTrue((p>0).all())
            np.testing.assert_allclose(p.sum(axis=1),1.,rtol=0,atol=1e-12)
            self.assertTrue((np.diff(p[:,0])>=0).all() and (np.diff(p[:,2])<=0).all())
            neutral.append(p[50])
        np.testing.assert_allclose(neutral,np.tile(neutral[0],(3,1)),rtol=0,atol=1e-12)

    def test_symmetric_binary_calibration(self):
        grid = np.linspace(.002,.998,257)
        s,i,_ = calibrate([.25,.8,.55,.85],[0,1,1,0],grid,True)
        for p in (s,i):
            self.assertTrue(np.all(np.diff(p)>=0))
            np.testing.assert_allclose(p+p[::-1],1.,atol=1e-10)
