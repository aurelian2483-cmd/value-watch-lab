import unittest
import numpy as np
from service_order import law,WINS,FIRST


class OrderTests(unittest.TestCase):
    def test_count_marginals_and_conditional_draw(self):
        p,beta=law(np.arange(16)**2)
        np.testing.assert_allclose(p.sum(axis=1),1)
        for k in range(5):
            mask=WINS==k
            np.testing.assert_allclose(p[1,mask].sum(),p[2,mask].sum())
        mask=WINS==2
        np.testing.assert_allclose(np.bincount(FIRST[mask],weights=p[1,mask])/p[1,mask].sum(),np.array([1,4,1])/6)
