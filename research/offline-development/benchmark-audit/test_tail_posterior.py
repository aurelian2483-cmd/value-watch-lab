import unittest
import numpy as np
from scipy.special import ndtr,softmax
from posterior_draw import TEMPERATURE,DRAW,SAMPLERS,sampling
from tail_splice import cdf,fit,tail


class TailPosteriorTests(unittest.TestCase):
    def test_splice_and_support(self):
        z=np.linspace(-5,5,201)
        for u in (1.,1.5):
            p=cdf(z,u,.4,-.3,.4)
            self.assertTrue(np.all(np.diff(p)>0))
            np.testing.assert_allclose(p,1-p[::-1],atol=1e-13)
            np.testing.assert_allclose(cdf(np.array([-u,u]),u,.4,.4,.4),ndtr([-u,u]))
            self.assertGreater(tail(5.,.4,-.3,.4,True),0)
            a,b,shape,n=fit(np.array([]),u)
            self.assertEqual((a,0,0),(b,shape,n))

    def test_seeded_samplers_recover_known_means(self):
        lm=-.5*(((TEMPERATURE[:,None]-.9)/.16)**2+((DRAW-.1)/.17)**2)
        ref=softmax(lm)
        target=[ref.sum(axis=1)@TEMPERATURE,ref.sum(axis=0)@DRAW]
        for i,name in enumerate(SAMPLERS):
            w,_=sampling(lm,name,42+i,draws=512,burn=256)
            np.testing.assert_allclose([w.sum(axis=1)@TEMPERATURE,w.sum(axis=0)@DRAW],target,atol=.055)
