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

    def test_stage_law_matches_constant_weights(self):
        from stage_law import inclusion
        from hong_kong import top_four
        w = np.arange(1.,9.)
        np.testing.assert_allclose(inclusion(w,[1.]*4),top_four(w))
        np.testing.assert_allclose(inclusion(np.ones(8),[1.,.85,.75,.65]),np.full(8,.5))

    def test_fitted_place_slopes_wait_twenty_dates(self):
        from stage_law import learn
        w = np.linspace(-1,1,6)
        fields = [(i,i,w,np.arange(1,7)) for i in range(21)]
        first,receipt = learn(fields)
        self.assertEqual(receipt[0]["prior_fields"],20)
        np.testing.assert_array_equal(first[19][0],np.ones(4))
        fields[-1] = (20,20,w,np.arange(6,0,-1))
        second,_ = learn(fields)
        np.testing.assert_array_equal(first[20][1],second[20][1])
