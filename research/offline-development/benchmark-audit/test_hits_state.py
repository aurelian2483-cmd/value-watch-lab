import unittest
from datetime import date,timedelta
import numpy as np
from latent_form import TeamState,VAR
from hits_rank import Hits


class ChronologicalEstimates(unittest.TestCase):
    def test_disconnected_components_and_tie(self):
        graph = Hits()
        day = date(2020,1,1)
        graph.add(day,"a","b",1)
        graph.add(day,"c","d",0)
        with self.assertRaises(AssertionError):
            graph.ratings(day)
        authority,balanced = graph.ratings(day+timedelta(days=1))
        for v in (authority,balanced):
            self.assertGreater(v["a"],v["b"])
            self.assertAlmostEqual(v["c"],v["d"])
        self.assertEqual(graph.ratings(day+timedelta(days=366)),({},{}))

    def test_joint_update_and_elapsed_half_life(self):
        state = TeamState(True)
        day = date(2020,1,1)
        pair = [(("attack","a"),("defence","b"))]
        x = state.prepare(day,pair)
        state.update(x,np.array([1.]))
        np.testing.assert_allclose(state.mean,VAR/(1+2*VAR))
        cov = state.cov.copy()
        self.assertLess(cov[0,1],0)
        mean = state.mean.copy()
        state.prepare(day+timedelta(days=90),pair)
        np.testing.assert_allclose(state.mean,mean/2)
        np.testing.assert_allclose(state.cov,cov/4+np.eye(2)*.75*VAR)
