import unittest
from datetime import date,timedelta
import numpy as np
from segment_factor import fit_factor
from change_segments import Segments,BayesianChanges
from segment_sports import predict
from rate_clusters import cluster
from stationarity import stats


class TestSegmentFactor(unittest.TestCase):
    def test_pelt_equals_unpruned_for_every_prefix(self):
        states = Segments(),Segments(prune=False)
        for y in [0]*6+[4]*5+[-1,1]*8:
            for s in states:
                s.add(y)
            self.assertEqual(states[0].start,states[1].start)
            self.assertAlmostEqual(states[0].cost[-1],states[1].cost[-1])
        self.assertGreater(states[0].start,0)

    def test_hazard_extremes(self):
        for hazard in [0.,1.]:
            s = BayesianChanges(hazard)
            for v in [1.,3.,2.]:
                s.add(v)
            self.assertAlmostEqual(s.weights.sum(),1.)
            self.assertAlmostEqual(s.estimate(),0. if hazard else 6/7)

    def test_week_pairs_exclude_missing_week(self):
        seq = [(wk,np.array([v,-v])) for wk,v in [(1,1.),(3,2.),(4,3.)]]
        loading,phi,_,_,n = fit_factor([seq])
        self.assertEqual(n,1)
        self.assertAlmostEqual(phi,12/33)
        self.assertAlmostEqual(loading[0],1/np.sqrt(2))

    def test_pelt_delayed_release(self):
        first = date(2020,1,1)
        rows = [(first+timedelta(days=k),2020,"a","b",0,[.5,0.,.5]) for k in [0,1,42]]
        values = list(predict(rows,42,True,1.))
        self.assertEqual([v[-1] for v in values[:2]],[0.,0.])
        self.assertGreater(values[2][-1],0.)

    def test_affine_statistics_and_clusters(self):
        x = np.random.default_rng(71).normal(size=(3,32))
        np.testing.assert_allclose(stats(x),stats(3*x+2))
        points = np.repeat([[-3.,0.],[-1.,0.],[1.,0.],[3.,0.]],3,axis=0)
        centers,idx,_ = cluster(points)
        np.testing.assert_array_equal(points,centers[idx])
