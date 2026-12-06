import unittest
from datetime import date,timedelta
import numpy as np

from rank_walk import RankWalk,gaps


class CreditWalk(unittest.TestCase):
    def test_release_dangling_symmetry_and_expiry(self):
        graph = RankWalk()
        day = date(2020,1,1)
        graph.add(day,"strong","weak",1)
        with self.assertRaises(AssertionError):
            graph.ratings(day)
        ranks = graph.ratings(day+timedelta(days=365))
        self.assertTrue(all(x>0 for x in gaps(ranks,"strong","weak")))
        np.testing.assert_allclose(gaps(ranks,"weak","strong"),-np.array(gaps(ranks,"strong","weak")))
        self.assertEqual(graph.ratings(day+timedelta(days=366)),({},{}))

    def test_draw_produces_equal_mass(self):
        graph = RankWalk()
        day = date(2020,1,1)
        graph.add(day,"a","b",0)
        self.assertEqual(gaps(graph.ratings(day+timedelta(days=1)),"a","b"),[0.,0.])
