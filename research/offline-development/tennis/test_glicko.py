import unittest
from datetime import date
from glicko import update

class GlickoReference(unittest.TestCase):
    def test_worked_example(self):
        day = date(2020,1,1)
        ratings = {a:(r,sd,day) for a,r,sd in [('P',1500,200),('A',1400,30),('B',1550,100),('C',1700,300)]}
        cohort = [(day,i,'Hard',w,l) for i,(w,l) in enumerate([('P','A'),('B','P'),('C','P')])]
        update(ratings,cohort,day)
        self.assertEqual(round(ratings['P'][0]),1464)
        self.assertAlmostEqual(ratings['P'][1],151.4,places=1)
