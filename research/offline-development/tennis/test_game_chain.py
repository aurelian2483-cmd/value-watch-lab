import unittest
from game_chain import chain,hold


class GameChecks(unittest.TestCase):
    def test_fair_game_and_boundaries(self):
        self.assertAlmostEqual(chain(.5)[1],6.75)
        for p in [0.,.01,.2,.5,.7,.99,1.]:
            h,n=chain(p)
            self.assertAlmostEqual(h,hold(p))
            self.assertAlmostEqual(n,chain(1-p)[1])
        self.assertEqual(chain(1.)[1],4.)
