import unittest
from datetime import date, timedelta

import numpy as np
from head_to_head import baseline_seasons  # initializes the shared replay import path
from finalist_influence import signed_rank
from lag_models import Switching, fit
from lag_sports import forecasts
from robust_margin import distribution, fit as fit_lines


class TestLagModels(unittest.TestCase):
    def test_lag_matrix_uses_previous_to_current_direction(self):
        series = np.array([[1.,0.],[0.,1.],[0.,0.]])
        ma, ar, joint = fit([series])
        np.testing.assert_allclose(ar,0.)
        np.testing.assert_allclose(joint,[[0.,1/26],[0.,0.]])
        self.assertTrue(np.all(abs(ma)<.8))

    def test_switching_has_no_current_observation_at_issuance(self):
        day = date(2020,9,1)
        model = Switching([-.2,.2])
        mass,e = model.issue("club",day,1.)
        np.testing.assert_array_equal(mass,model.issue("club",day,1.)[0])
        model.observe(e,3)
        with self.assertRaises(AssertionError):
            model.issue("club",day,1.)
        forecast,_ = model.issue("club",day+timedelta(days=7),1.)
        self.assertAlmostEqual(forecast.sum(),1.)
        self.assertFalse(np.allclose(mass,forecast))

    def test_robust_lines_and_empirical_boundaries(self):
        x = np.arange(10.)
        params,n = fit_lines(x,2*x-3)
        np.testing.assert_allclose(params,[[2.,-3.]]*4)
        self.assertEqual(n,len(x))
        p = distribution(0,[1,0],np.array([-1.,0.,1.]),np.full(3,1/3))
        np.testing.assert_allclose(p,np.full(3,1/3))

    def test_ties_and_exact_signed_rank(self):
        self.assertEqual(signed_rank([1,1,1,0])["raw_two_sided_p"],.25)
        self.assertEqual(signed_rank([-1,1])["raw_two_sided_p"],1.)

    def test_sports_wait_for_cutoff(self):
        first = date(2018,1,1)
        rows = [(first+timedelta(days=k),2018,"a","b",0,[.5,0.,.5]) for k in (0,1,41,42)]
        result = list(forecasts(rows,42,.2,True))
        self.assertEqual([r[-1] for r in result[:3]],[0.,0.,0.])
        self.assertAlmostEqual(result[-1][-1],.4)
