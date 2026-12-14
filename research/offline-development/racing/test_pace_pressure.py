import unittest
import numpy as np
from pace_pressure import pressure
from sampling_accuracy import estimates


class TestPacePressure(unittest.TestCase):
    def test_only_faster_rivals_to_inside_contribute(self):
        np.testing.assert_allclose(pressure(np.array([3,1,2]),np.array([.2,.5,.1])),[-.15,0.,-.2])

    def test_equal_field_importance_weights_and_totals(self):
        p, ess = estimates(np.ones(9),np.random.default_rng(73))
        np.testing.assert_allclose(p[-1],p[0])
        np.testing.assert_allclose(p.sum(axis=1),4.)
        self.assertAlmostEqual(ess,256.)

    def test_ground_sectionals_wait_for_the_next_date(self):
        from sectional_context import contexts
        race = dict(distance=1200,surface="turf",going="good")
        runners = [dict(horse_id=str(i),position_sec1=str(i)) for i in range(1,6)]
        rows = [(day,i,race,runners) for i,day in enumerate([1,1,2])]
        early = {i:(np.zeros(5),np.zeros(5)) for _,i,_,_ in rows}
        surface,going = contexts(rows,early)
        np.testing.assert_array_equal(going[1][1],np.zeros(5))
        np.testing.assert_array_equal(surface[2][1],np.full(5,2))
        self.assertAlmostEqual(surface[2][0][0],1/7)
        self.assertAlmostEqual(going[2][0][0],(1+5/7)/7)
