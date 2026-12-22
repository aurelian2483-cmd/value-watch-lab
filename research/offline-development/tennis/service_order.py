"""First-four-point sequences of complete conventional Wimbledon service games."""
import hashlib
import json
import sys
from collections import Counter,defaultdict
from itertools import product
from pathlib import Path

import numpy as np
from scipy.optimize import minimize_scalar
from scipy.stats import hypergeom
from deuce_returns import files,parse

PATTERNS = np.array(list(product([0,1],repeat=4)))
WINS = PATTERNS.sum(axis=1)
FIRST = PATTERNS[:,:2].sum(axis=1)
SWITCHES = np.sum(np.diff(PATTERNS,axis=1)!=0,axis=1)
NAMES = ["prior_iid","prior_count_uniform_order","prior_count_fitted_order"]


def law(counts):
    n = counts.sum()
    p = (WINS@counts+62)/(4*n+100)
    iid = p**WINS*(1-p)**(4-WINS)
    marginal = np.bincount(WINS,weights=counts+40*iid)/(n+40)
    def probs(beta):
        weights = np.exp(beta*SWITCHES)
        normalizers = np.bincount(WINS,weights=weights)
        return marginal[WINS]*weights/normalizers[WINS]
    opt = minimize_scalar(lambda b: -counts@np.log(probs(b))+12.5*b*b,bounds=(-2,2),method="bounded")
    assert opt.success
    return np.array([iid,probs(0),probs(opt.x)]),opt.x


def edition_table(folder, year):
    prefix = str(year)+"-wimbledon-"
    matches = {r["match_id"] for r in files(folder,prefix+"matches.csv")}
    points = files(folder,prefix+"points.csv")
    groups = defaultdict(list)
    for r in points:
        match = r["match_id"]
        if match.split("-")[-1].startswith("1") and r["PointNumber"]!="0":
            assert match in matches
            groups[(match,r["SetNo"],r["GameNo"])].append(r)
    bymatch = defaultdict(lambda:np.zeros(16))
    audit = Counter()
    keys = []
    for key,game in groups.items():
        reason,_ = parse(game)
        audit[reason]+=1
        if reason not in ("no_deuce","observed_deuce"):
            continue
        ix = sum((r["PointWinner"]==r["PointServer"])*(8>>i) for i,r in enumerate(game[:4]))
        bymatch[key[0]][ix]+=1
        keys.append("|".join(key))
    table = np.array(list(bymatch.values()))
    return table, keys, audit


def replay(folder):
    counts = np.zeros(16)
    report = {}
    for year in range(2011,2015):
        table, keys, audit = edition_table(folder,year)
        actual = table.sum(axis=0)
        record = dict(training_games=int(counts.sum()),scored_games=int(actual.sum()),matches=len(table),
            fixture_sha256=hashlib.sha256("\n".join(keys).encode()).hexdigest(),coverage=audit)
        if year>2011:
            probs,beta = law(counts)
            assert np.all(probs>0) and np.allclose(probs.sum(axis=1),1)
            losses = table@(-np.log(probs)).T
            totals = losses.sum(axis=0)
            boot = np.random.default_rng(191219+year).integers(len(table),size=(20000,len(table)))
            sums = losses[boot].sum(axis=1)
            diag = {}
            for k in range(5):
                mask = WINS==k
                obs = np.bincount(FIRST[mask],weights=actual[mask],minlength=3)
                expected = hypergeom.pmf(np.arange(3),4,k,2)
                diag[k] = dict(n=int(obs.sum()),observed=obs.tolist(),null_prob=expected.tolist())
                assert np.allclose(np.bincount(FIRST[mask],minlength=3)/mask.sum(),expected)
            record.update(beta=beta,conditional_first_two=diag,metrics={},contrasts={})
            for i,name in enumerate(NAMES):
                freq = actual/actual.sum()
                record["metrics"][name]=dict(log_loss=totals[i]/actual.sum(),
                    brier=1+probs[i]@probs[i]-2*probs[i]@freq,
                    class_bias=(probs[i]-freq).tolist(),mean_switch_bias=(probs[i]-freq)@SWITCHES)
            for i,j in [(0,1),(0,2),(1,2)]:
                gain = 100*(1-sums[:,j]/sums[:,i])
                record["contrasts"][NAMES[j]+"_vs_"+NAMES[i]]=dict(gain_pct=100*(1-totals[j]/totals[i]),
                    adjusted_interval=np.quantile(gain,[.025/9,1-.025/9]).tolist())
        report[year]=record
        counts+=actual
    return report


if __name__=="__main__":
    print(json.dumps(replay(Path(sys.argv[1])),indent=2))
