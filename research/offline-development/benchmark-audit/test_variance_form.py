import unittest
from datetime import date, timedelta
import numpy as np
from margin_quantiles import fit as fit_quantiles
from serial_errors import statistics
from variance_form import forecast, fit
from variance_sports import forecasts


class TestVarianceReplay(unittest.TestCase):
    def test_underdispersion_returns_poisson(self):
        rates = np.array([2.4, .8])
        p, alpha = forecast(rates,[.6,.8])
        np.testing.assert_array_equal(alpha,[0,0])
        np.testing.assert_allclose(p,forecast(rates,[1,1])[0])
        self.assertEqual(fit([]),(1.,1.,0.))

    def test_signed_and_squared_sequence_statistics(self):
        dw,q = statistics(np.array([[-1,1,-1,1,-1,1]],dtype=float))
        self.assertAlmostEqual(dw[0],20/6)
        self.assertGreater(q[0],0.)

    def test_constant_margin_quantile(self):
        beta = fit_quantiles(np.ones((5,1)),[3]*5)
        np.testing.assert_allclose(beta,3.)

    def test_variance_trigger_waits_for_release(self):
        start = date(2021,1,1)
        base = [.01,0.,.99]
        rows = [(start+timedelta(days=k),2021,"a","b",0,base) for k in range(3)]
        result = list(forecasts(rows,2,True))
        self.assertEqual([r[-1] for r in result],[0,0,1])
        self.assertAlmostEqual(result[-1][3][1][0],.059)


if __name__=="__main__":
    unittest.main()
