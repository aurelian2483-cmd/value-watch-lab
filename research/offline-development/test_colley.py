import unittest
from datetime import date,timedelta
from colley import Colley,difference

class ColleyTests(unittest.TestCase):
    def test_closed_form_and_elapsed_boundary(self):
        day = date(2020,1,1)
        graph = Colley()
        graph.record(day,"A","B",1)
        with self.assertRaises(AssertionError):
            graph.ratings(day)
        pair = graph.ratings(day+timedelta(days=365))
        self.assertAlmostEqual(pair["A"],.625)
        self.assertAlmostEqual(pair["B"],.375)
        self.assertEqual(difference(pair,"C","D"),0.)
        self.assertEqual(graph.ratings(day+timedelta(days=366)),{})

    def test_win_and_reversed_win_cancel(self):
        day = date(2020,1,1)
        graph = Colley()
        graph.record(day,"A","B",1)
        graph.record(day,"B","A",1)
        graph.record(day,"A","C",0)
        for r in graph.ratings(day+timedelta(days=1)).values():
            self.assertAlmostEqual(r,.5)
