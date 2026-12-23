"""Model averaging with exact conjugate marginal likelihoods for four-point sequences."""
import json
import sys
from pathlib import Path
import numpy as np
from scipy.special import betaln,gammaln,softmax
from information_criteria import FITS,run
from service_order import PATTERNS,WINS

NAMES = ["iid", "position", "count_uniform", "saturated", "equal_pool", "evidence_pool"]


def log_dirichlet_integral(counts):
    k = len(counts)
    return gammaln(k/2)-gammaln(counts.sum()+k/2)+np.sum(gammaln(counts+.5)-gammaln(.5))


def laws(counts):
    n = counts.sum()
    w = counts@WINS
    a,b = w+.5,4*n-w+.5
    iid = np.exp(betaln(a+WINS,b+4-WINS)-betaln(a,b))
    pos = counts@PATTERNS
    pp = (pos+.5)/(n+1)
    multiplicity = np.bincount(WINS)
    total = np.bincount(WINS,weights=counts)
    lse = np.array([betaln(a,b)-betaln(.5,.5),
                    np.sum(betaln(pos+.5,n-pos+.5)-betaln(.5,.5)),
                    log_dirichlet_integral(total)-total@np.log(multiplicity),
                    log_dirichlet_integral(counts)])
    models = np.stack([iid,np.where(PATTERNS,pp,1-pp).prod(axis=1),
                       ((total+.5)/(n+2.5)/multiplicity)[WINS],(counts+.5)/(n+8)])
    np.testing.assert_allclose(models.sum(axis=1),1,rtol=1e-9)
    return models,lse


def fit(counts):
    models,evidence = laws(counts)
    weights = softmax(evidence)
    for j,unit in enumerate(np.eye(16)):
        _,next_evidence = laws(counts+unit)
        np.testing.assert_allclose(next_evidence-evidence,np.log(models[:,j]),rtol=0,atol=1e-8)
    return np.vstack([models,models.mean(axis=0),weights@models]),dict(
        models=FITS,equal_model_prior=.25,training_games=int(counts.sum()),
        log_evidence=evidence.tolist(),posterior=weights.tolist())


if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1]),fit,NAMES),indent=2,allow_nan=False))
