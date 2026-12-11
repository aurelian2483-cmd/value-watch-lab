import unittest
from datetime import date,timedelta
from itertools import product
import numpy as np
from club_strength import correction
from gaussian_rating import Ratings,base_thresholds
from joint_rating import Joint
from slate_counts import convolution,distribution


class TestClubResearch(unittest.TestCase):
    def test_hierarchy_matches_joint_normal_equations(self):
        stats = {"a":(3,2.),"b":(6,-2.)}
        # Common intercept plus two club deviations with independent precision five.
        x = np.array([[1,1,0],[1,0,1]])
        beta = np.linalg.solve(np.diag([25,5,5])+x.T@np.diag([3,6])@x,x.T@[2.,-2.])
        self.assertAlmostEqual(correction(stats,"a",.2),beta[0]+beta[1])
        self.assertAlmostEqual(correction(stats,"new",.2),beta[0])

    def test_single_rating_update_matches_joint_marginals(self):
        d = date(2020,1,1)
        ratings,joint = Ratings(),Joint()
        joint.advance(d,[("a","b")])
        p,context = ratings.issue(d,"a","b",(-.53,.17))
        np.testing.assert_allclose(p,joint.law("a","b")[0])
        for label in (0,1,2):
            one,full = Ratings(),Joint()
            full.advance(d,[("a","b")])
            full.update("a","b",label)
            one.release(d,one.factors(context,label))
            np.testing.assert_allclose([one.prior(t,d)[0] for t in ("a","b")],full.mean)
            np.testing.assert_allclose([one.prior(t,d)[1] for t in ("a","b")],np.diag(full.cov))
        p,_ = ratings.issue(d,"a","b",base_thresholds([.4,0.,.6]))
        self.assertEqual(p[1],0.)

    def test_delayed_ratings_exclude_pending_results(self):
        from rating_sports import forecasts
        d = date(2020,1,1)
        rows = [(d+timedelta(days=i),2020,"a","b",0,[.5,0.,.5]) for i in range(3)]
        out = list(forecasts(rows,2,False))
        self.assertEqual(out[0][3][1][0],out[1][3][1][0])
        self.assertGreater(out[2][3][1][0],out[0][3][1][0])

    def test_count_laws_match_enumeration(self):
        probs = np.array([[.2,.5,.3],[.6,.1,.3],[.4,.4,.2]])
        exact = np.zeros((4,4))
        for row in product(range(3),repeat=3):
            exact[row.count(0),row.count(1)] += np.prod(probs[np.arange(3),row])
        np.testing.assert_allclose(exact,convolution(probs))
        q = np.tile(probs[0],(3,1))
        np.testing.assert_allclose(distribution(3,q[0],np.inf),convolution(q))
        self.assertAlmostEqual(distribution(3,q[0],10).sum(),1.)
