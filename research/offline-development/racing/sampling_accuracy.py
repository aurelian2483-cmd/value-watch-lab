"""Compare six equal-budget top-four probability estimators against exact enumeration."""
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from hong_kong import run, top_four

N = 256
REPEATS = 12
METHODS = ["independent","antithetic","one_draw_stratified","latin_hypercube","win_control","importance"]


def places(u,weights):
    times = -np.log(np.maximum(u,np.finfo(float).tiny))/weights
    return np.argsort(times,axis=1)[:,:4]


def inclusion(rank,n,weight=None):
    counts = np.bincount(rank.ravel(),weights=None if weight is None else np.repeat(weight,4),minlength=n)
    return counts / len(rank)


def estimates(weights,rng):
    n = len(weights)
    u = rng.random((N,n))
    ranks = places(u,weights)
    independent = inclusion(ranks,n)
    half = u[:N//2]
    anti = inclusion(places(np.concatenate([half,1-half]),weights),n)
    stratified = u.copy()
    j = np.argmax(weights)
    stratified[:,j] = (np.repeat(np.arange(16),N//16)+u[:,j])/16
    lhs = (np.column_stack([rng.permutation(N) for _ in range(n)])+u)/N
    win_sample = np.bincount(ranks[:,0],minlength=n)/N
    control = independent - .5*(win_sample-weights/weights.sum())
    proposal = weights**.65
    proposed = places(u,proposal)
    ratio = np.ones(N)
    left,other = np.full(N,weights.sum()),np.full(N,proposal.sum())
    for j in proposed.T:
        ratio *= (weights[j]/left)/(proposal[j]/other)
        left -= weights[j]
        other -= proposal[j]
    draws = np.array([independent,anti,inclusion(places(stratified,weights),n),
                      inclusion(places(lhs,weights),n),control,inclusion(proposed,n,ratio)])
    return draws, ratio.sum()**2/(ratio@ratio)


def evaluate(path):
    # Sample a deterministic subset of each inspected window before examining errors.
    from hong_kong import load
    days = sorted({r[0] for r in load(path)[0]})
    report = {}
    for label,through in [("earlier",days[-121]),("later",None)]:
        rng = np.random.default_rng(20261212)
        daily = defaultdict(list)
        invalid = np.zeros(len(METHODS),int)
        signed = np.zeros(len(METHODS))
        worst = np.zeros(len(METHODS))
        selection_index, n_values, min_ess = 0, 0, N
        def record(day,race,models):
            nonlocal selection_index,n_values,min_ess
            index = selection_index
            selection_index += 1
            if index % 10:
                return
            weights = np.exp(models[3])
            exact = top_four(weights)
            err = []
            for _ in range(REPEATS):
                approx,ess = estimates(weights,rng)
                min_ess = min(min_ess,ess)
                invalid[:] += ((approx<0)|(approx>1)).sum(axis=1)
                err.append(approx-exact)
                n_values += len(exact)
            error = np.array(err)
            signed[:] += error.sum(axis=(0,2))
            worst[:] = np.maximum(worst,abs(error).max(axis=(0,2)))
            daily[day].append((error**2).mean(axis=(0,2)))
        source = run(path,observe_models=record,through=through)
        assert selection_index == source["sample"]["scored_races"]
        # Preserve empty dates among the window's 120 dates in circular blocks.
        window_days = [d for d in days if through is None or d<=through][-120:]
        sums = np.array([np.sum(daily[d],axis=0) if daily[d] else np.zeros(len(METHODS)) for d in window_days])
        mse = sums.sum(axis=0)/sum(map(len,daily.values()))
        boot_rng = np.random.default_rng(20261213)
        starts = boot_rng.integers(120,size=(20000,30))
        idx = ((starts[:,:,None]+np.arange(4))%120).reshape(-1,120)
        sampled = sums[idx].sum(axis=1)
        reduction = 100*(1-sampled/sampled[:,[0]])
        interval = np.quantile(reduction,[.025/10,1-.025/10],axis=0)
        report[label] = dict(available_races=selection_index,sampled_races=sum(map(len,daily.values())),
            replicates=REPEATS,draws_per_replicate=N,runner_estimates_per_method=n_values,
            min_importance_effective_sample_size=min_ess,methods={m:dict(rmse=np.sqrt(mse[i]),
            mse_reduction_pct=100*(1-mse[i]/mse[0]),adjusted_block_interval_pct=interval[:,i].tolist(),
            mean_signed_runner_error=signed[i]/n_values,max_absolute_runner_error=worst[i],
            outside_unit_interval=int(invalid[i])) for i,m in enumerate(METHODS)})
    return report


if __name__ == "__main__":
    print(json.dumps(evaluate(Path(sys.argv[1])),indent=2))
