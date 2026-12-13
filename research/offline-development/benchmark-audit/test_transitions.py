import unittest
from datetime import date,timedelta
import numpy as np
from integrated_form import smoothing
from margin_law import MARGIN,crps
from outcome_transitions import issue


class TestTransitions(unittest.TestCase):
    def test_delayed_mixed_cohort_and_orientation(self):
        day = date(2020,1,1)
        base = [.5,0.,.5]
        rows = [(day,2020,"a","b",0,base),(day,2020,"a","c",2,base)]
        rows += [(day+timedelta(days=k),2020,"a","b",0,base) for k in [1,42]]
        reports = list(issue(rows,42))
        np.testing.assert_allclose(reports[2][-1],[base]*4)
        self.assertGreater(reports[3][-1][1][0],.5)
        np.testing.assert_allclose(reports[3][-1][2],base)
        mirrored = list(issue([(d,s,b,a,2-y,p[::-1]) for d,s,a,b,y,p in rows],42))
        np.testing.assert_allclose(reports[3][-1],np.array(mirrored[3][-1])[:,::-1])

    def test_crps_point_mass(self):
        mass = np.array([MARGIN==3],float)
        self.assertEqual(crps(mass,np.array([-2]))[0],5)

    def test_zero_history_smoothing(self):
        np.testing.assert_array_equal(smoothing([np.zeros((10,2))]),[0.,0.])
