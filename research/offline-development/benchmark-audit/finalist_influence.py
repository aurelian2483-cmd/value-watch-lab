"""Paired deletion and resampling sensitivity for the November finalist on development only."""
import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
from scipy.stats import rankdata
from head_to_head import baseline_seasons
from opponent_strength import HERE, blocks
from paired_hac import holm
from six_seasons import run as finalist_replay


def gain(loss):
    return 100*(1-loss[...,1]/loss[...,0])


def signed_rank(values):
    x = np.asarray(values)
    x = x[x!=0]
    ranks = rankdata(abs(x))
    observed = ranks[x>0].sum()
    sums = np.array([0.])
    for rank in ranks:
        sums = np.r_[sums,sums+rank]
    center = ranks.sum()/2
    p = np.mean(abs(sums-center)>=abs(observed-center))
    return dict(nonzero_blocks=len(x),positive_rank_sum=observed,raw_two_sided_p=p)


def run(folder):
    prior = json.loads((HERE/"finalist_ranking_results.json").read_text())
    report = {}
    for season,games,rows,digest,_ in baseline_seasons(folder):
        locked = {r["id"].split("|",1)[1]:r for r in finalist_replay("inspected",games)}
        assert set(locked)=={r["id"] for r in rows}
        p = np.array([[r["p"],locked[r["id"]]["forecasts"][3]] for r in rows])
        y = np.array([r["y"] for r in rows])
        assert all(locked[r["id"]]["winner_index"]==r["y"] for r in rows)
        loss = -np.log(p[np.arange(len(y)),:,y])
        np.testing.assert_allclose(loss.mean(axis=0),prior[season]["mean_log_losses"],atol=1e-12,rtol=0)
        weeks = [date.fromisoformat(r["id"][:10]).isocalendar()[:2] for r in rows]
        dates = [date.fromisocalendar(*week,1) for week in weeks]
        first = min(dates)
        keys = np.array([(d-first).days//28 for d in dates])
        groups = [loss[keys==k] for k in np.unique(keys)]
        total = loss.sum(axis=0)
        leave = np.array([gain(total-g.sum(axis=0)) for g in groups])
        loo = gain(total-loss)
        rng = np.random.default_rng(20261212)
        iid = np.concatenate([gain(loss[rng.integers(len(y),size=(250,len(y)))].sum(axis=1)) for _ in range(80)])
        report[season] = dict(paired=len(y),fixture_sha256=digest,point_gain_pct=gain(total),
            iid_adjusted_pct=np.quantile(iid,[.025/6,1-.025/6]).tolist(),
            calendar_blocks_pct=blocks(p,y,weeks,6),
            delete_fixture_range_pct=[loo.min(),loo.max()],
            fixture_jackknife_se_pct=np.sqrt((len(y)-1)/len(y)*np.square(loo-loo.mean()).sum()),
            delete_block_range_pct=[leave.min(),leave.max()],
            block_details=[dict(first_monday=dates[int(np.flatnonzero(keys==k)[0])].isoformat(),
                n=len(g),loss_difference_sum=float((g[:,0]-g[:,1]).sum()),gain_without_block_pct=val)
                for k,g,val in zip(np.unique(keys),groups,leave)],
            signed_rank=signed_rank([np.mean(g[:,0]-g[:,1]) for g in groups]))
    holm([r["signed_rank"] for r in report.values()])
    return report


if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2))
