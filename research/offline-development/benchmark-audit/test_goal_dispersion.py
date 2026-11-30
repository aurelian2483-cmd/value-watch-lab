import unittest
import numpy as np
from goal_dispersion import forecasts, marginal

class GoalDispersion(unittest.TestCase):
    def test_marginal_moments(self):
        for a,z in [(0.,0.),(.1,0.),(.5,0.),(0.,.05)]:
            p = marginal(2.,a,z,256)
            k = np.arange(len(p))
            self.assertAlmostEqual(sum(p),1.)
            self.assertAlmostEqual(p@k,2.)
            self.assertAlmostEqual(p@((k-2.)**2),2.+4.*(a+z)/(1-z))

    def test_update_after_entire_date(self):
        h = marginal(1.)
        draw = np.sum(h**2)/sum(h)**2
        base = [(1-draw)/2,draw,(1-draw)/2]
        rows = [dict(id=d+'|'+team+'|A',rates=[1,1],p=base,y=1) for d,team in
                [('2024-01-01','B'),('2024-01-01','C'),('2024-01-02','D')]]
        goals = {r['id']:[1,1] for r in rows}
        before = forecasts(rows,goals)[0]
        goals[rows[0]['id']] = [14,14]
        after = forecasts(rows,goals)[0]
        np.testing.assert_array_equal(before[:2],after[:2])
        self.assertFalse(np.allclose(before[2,2],after[2,2]))
