import unittest
import numpy as np
from paired_hac import compare, holm

class PairedInference(unittest.TestCase):
    def test_week_weighting_and_zero_lag(self):
        d = np.array([2.,1.,-1.])
        r = compare(d,[(2023,1),(2023,1),(2023,3)],0)
        avg = 2/3
        self.assertAlmostEqual(r['mean_loss_advantage'],avg)
        self.assertEqual(r['calendar_weeks'],3)
        self.assertAlmostEqual(r['standard_error'],np.hypot(3-2*avg,-1-avg)/3)

    def test_holm_monotone(self):
        records = [dict(raw_two_sided_p=p) for p in [.01,.04,.011]]
        holm(records)
        np.testing.assert_allclose([r['holm_p'] for r in records],[.03,.04,.03])
