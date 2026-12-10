import unittest
from datetime import date,timedelta
import numpy as np
from gp_errors import predict,kernel
from pit_transport import transform,contribution,statistics
from robust_errors import RecentErrors


class TestResearchReplay(unittest.TestCase):
    def test_reference_excludes_latest_and_honors_cutoff(self):
        h = RecentErrors()
        d = date(2020,1,1)
        for i,x in enumerate([0.,1.]*6+[3.]):
            h.append(d+timedelta(days=i),"team",x)
        with self.assertRaises(AssertionError):
            h.signals(d+timedelta(days=12),"team")
        signals,ready = h.signals(d+timedelta(days=13),"team")
        self.assertTrue(ready)
        np.testing.assert_array_equal(signals,[1,1,1])
        self.assertFalse(h.signals(d+timedelta(days=366),"team")[1])

    def test_pit_mixture_and_uniform_identity(self):
        p = np.array([.27,.42,.31])
        hist = np.array([contribution(p,y) for y in range(3)])
        np.testing.assert_allclose(hist.sum(axis=1),1.)
        np.testing.assert_allclose(p@hist,.1)
        np.testing.assert_allclose(transform(p,np.ones(10)),p)
        np.testing.assert_allclose(statistics(np.array([.25,.75]))[:2],[.25,1/24])

    def test_gaussian_evidence_matches_dense_reference(self):
        rates = np.array([[1.,1.],[2.,1.],[1.,2.]])
        y = np.array([[1.,0.],[.5,-.4],[-.5,.1]])
        gp,sd,residual,ratio = predict(rates,y,rates)
        cov = kernel(np.log(rates),np.log(rates))
        eye = np.eye(len(y))
        np.testing.assert_allclose(gp,cov@np.linalg.solve(cov+eye,y))
        def dev(c):
            return 2*np.linalg.slogdet(c)[1]+np.sum(y*np.linalg.solve(c,y))
        self.assertAlmostEqual(ratio,(dev(eye+.04)-dev(eye+cov))/2)
        self.assertLess(residual,1e-8)
        self.assertTrue((sd>0).all())
