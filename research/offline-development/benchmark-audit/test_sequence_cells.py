import unittest
import numpy as np
from sequence_football import samples
from sequence_cells import forward,initialize,objective,pack
from margin_shapes import cdf,interval


class TestSequenceCells(unittest.TestCase):
    def test_exact_gradients_with_padding(self):
        rng = np.random.default_rng(351)
        x,y = rng.normal(size=(4,5,2)),rng.normal(size=(4,2))
        lengths = np.array([0,2,4,5])
        for kind in ("lstm","gru"):
            p = initialize(kind,2)
            grad = objective(p,x,lengths,y,kind)[1]
            numerical = []
            for i in range(len(p)):
                shift = np.zeros_like(p)
                shift[i] = 1e-5
                numerical.append((objective(p+shift,x,lengths,y,kind)[0]-objective(p-shift,x,lengths,y,kind)[0])/2e-5)
            np.testing.assert_allclose(grad,numerical,atol=1e-8,rtol=1e-5)
            raw = forward(p,x,lengths,kind)[0]
            for i,n in enumerate(lengths):
                changed = x.copy()
                changed[i,:5-n] = 12.
                np.testing.assert_allclose(forward(p,changed,lengths,kind)[0],raw)

    def test_latest_five_and_preceding_date_only(self):
        x,n = pack([[v] for v in range(7)],1)
        np.testing.assert_array_equal(x[:,0],[2,3,4,4,4])
        self.assertEqual(n,5)
        rows = [dict(id=s,rates=[1.,1.]) for s in ("2022-01-01|A|B","2022-01-02|B|A")]
        games = [dict(date=s[:10],team1=s.split("|")[1],team2=s.split("|")[2],score={"ft":v})
                 for s,v in zip([r["id"] for r in rows],[[2,0],[3,1]])]
        x,l,_ = samples(rows,games)
        np.testing.assert_array_equal(l,[0,0,1,1])
        np.testing.assert_array_equal(x[2,-1],[-1,1])
        games[-1]["score"]["ft"] = [0,4]
        np.testing.assert_array_equal(samples(rows,games)[0],x)

    def test_integer_mass_and_reflection(self):
        z = np.arange(-10,11)
        np.testing.assert_allclose(cdf(z,"power_2"),cdf(z,"normal"))
        np.testing.assert_allclose(cdf(z,"skew_3"),1-cdf(-z,"skew_-3"),atol=1e-14)
        for name in ("normal","power_1.4","skew_3"):
            self.assertAlmostEqual(interval(z-.5,z+.5,name).sum(),1.,places=7)

    def test_fisher_unit_output_bias(self):
        from continual_gru import information
        x = np.ones((7,5,2))
        p = initialize("gru",2)
        diag = information(p,x,np.full(7,4))
        self.assertTrue(np.all(diag>=0))
        np.testing.assert_allclose(diag[-2:],[7.,7.])

    def test_embargo_crossing_year_boundary(self):
        from datetime import date
        from sequence_sports import develop
        def fixture(d,y):
            return d,d.year,"a","b",y,[.6,0.,.4]
        rows = [fixture(date(2020,10,1),0),fixture(date(2020,12,28),2),
                fixture(date(2021,1,1),0),fixture(date(2021,1,10),2)]
        first,audit = develop(rows,42)
        self.assertEqual(audit[2021]["prior_participant_dates"],2)
        rows[1] = fixture(date(2020,12,28),0)
        second,_ = develop(rows,42)
        for a,b in zip(first[-2:],second[-2:]):
            np.testing.assert_allclose(a[-1],b[-1])
