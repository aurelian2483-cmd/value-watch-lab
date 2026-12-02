import unittest
from datetime import date,timedelta
from massey import Margins,gap

class TestMarginRating(unittest.TestCase):
    def test_solution_components_expiry(self):
        graph = Margins()
        day = date(2020,1,1)
        graph.add(day,"A","B",4)
        graph.add(day,"C","D",-2)
        with self.assertRaises(AssertionError):
            graph.solve(day)
        ratings = graph.solve(day+timedelta(days=365))
        self.assertAlmostEqual(gap(ratings,"A","B"),4)
        self.assertAlmostEqual(ratings["A"][0],2)
        self.assertIsNone(gap(ratings,"A","C"))
        self.assertIsNone(gap(ratings,"A","E"))
        self.assertAlmostEqual(gap(graph.solve(day+timedelta(days=365),6),"A","B"),1)
        self.assertEqual(graph.solve(day+timedelta(days=366)),{})

    def test_outlier(self):
        graph = Margins()
        day = date(2020,1,1)
        for value in [0,0,0,0,15]:
            graph.add(day,"A","B",value)
        self.assertLess(gap(graph.solve(day+timedelta(days=1),6,1.5),"A","B"),
                        gap(graph.solve(day+timedelta(days=1),6),"A","B"))
