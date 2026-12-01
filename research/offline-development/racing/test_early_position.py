import unittest
import numpy as np
from early_position import features

class SectionalChronology(unittest.TestCase):
    def test_same_date_and_missing_ranks(self):
        def race(day,rid,places):
            return (day,rid,{"distance":"1200"},[{"horse_id":h,"position_sec1":v} for h,v in zip("AB",places)])
        races = [race(1,"a",["1","2"]),race(1,"b",["","2"]),race(2,"c",["2","1"])]
        first,coverage = features(races)
        self.assertEqual(coverage['skipped_sectional_races'],1)
        races[0] = race(1,"a",["2","1"])
        second,_ = features(races)
        for key in ["a","b"]:
            np.testing.assert_array_equal(first[key][0],second[key][0])
        np.testing.assert_allclose(first["c"][0],-second["c"][0])
        self.assertGreater(first["c"][0][0],0)
