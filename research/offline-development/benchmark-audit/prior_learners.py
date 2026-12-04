"""Frozen season-start classifiers, goal-rate regressions and out-of-season stacking."""
import hashlib
import json
import sys
from collections import defaultdict
from datetime import date
from itertools import groupby
from pathlib import Path

import numpy as np
import sklearn
from scipy.optimize import minimize
from scipy.spatial.distance import cdist
from scipy.stats import skellam
from sklearn.base import clone
from sklearn.discriminant_analysis import LinearDiscriminantAnalysis, QuadraticDiscriminantAnalysis
from sklearn.ensemble import AdaBoostClassifier, GradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import ElasticNet, Lasso, LogisticRegression
from sklearn.multiclass import OneVsRestClassifier
from sklearn.naive_bayes import GaussianNB
from sklearn.neighbors import KNeighborsRegressor
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVR
from sklearn.tree import DecisionTreeRegressor

from head_to_head import baseline_seasons
from opponent_strength import score_arrays

CLASSIFIERS = {
    "multinomial_logistic":LogisticRegression(C=.25, max_iter=1000),
    "gaussian_nb":GaussianNB(var_smoothing=.01),
    "linear_discriminant":LinearDiscriminantAnalysis(solver="lsqr", shrinkage=.2),
    "quadratic_discriminant":QuadraticDiscriminantAnalysis(reg_param=.25),
    "adaboost_one_vs_rest":OneVsRestClassifier(AdaBoostClassifier(n_estimators=30, learning_rate=.25, random_state=4)),
}
REGRESSORS = {
    "lasso_goals":Lasso(alpha=.04),
    "elastic_net_goals":ElasticNet(alpha=.08, l1_ratio=.5),
    "knn_goals":KNeighborsRegressor(n_neighbors=48),
    "tree_goals":DecisionTreeRegressor(max_depth=3, min_samples_leaf=40, random_state=4),
    "forest_goals":RandomForestRegressor(n_estimators=100, max_depth=5, min_samples_leaf=24, random_state=4, n_jobs=1),
    "boosted_goals":GradientBoostingRegressor(n_estimators=60, max_depth=2, min_samples_leaf=24, learning_rate=.04, random_state=4),
    "svr_goals":SVR(C=.25, epsilon=.2),
}
NAMES = ["source_recent_form", *CLASSIFIERS, *REGRESSORS, "kernel_goals", "prior_density_stack"]


def design(fixtures, rows, history):
    eligible = {r["id"]:r for r in rows}
    built = {}
    for ds, batch in groupby(sorted(fixtures, key=lambda g:g["date"]), key=lambda g:g["date"]):
        day = date.fromisoformat(ds).toordinal()
        games = list(batch)
        for g in games:
            h, a = g["team1"], g["team2"]
            key = "|".join((ds, h, a))
            if key not in eligible:
                continue
            features = list(np.log(eligible[key]["rates"]))
            for team in (h, a):
                prior = [r for r in history[team][-8:] if day-r[0] <= 365]
                assert all(r[0] < day for r in prior)
                features.extend((2*1.35 + sum(r[k] for r in prior))/(2+len(prior)) for k in (1,2))
                features.append(min(day-prior[-1][0],30)/30 if prior else 1.)
            built[key] = (features, g["score"]["ft"])
        for g in games:
            h, a = g["score"]["ft"]
            history[g["team1"]].append((day,h,a))
            history[g["team2"]].append((day,a,h))
    assert set(built) == set(eligible)
    x, goals = zip(*(built[r["id"]] for r in rows))
    return np.array(x), np.array(goals)


def probabilities(rates):
    h, a = np.clip(rates, .15, 4).T
    return np.column_stack((skellam.sf(0,h,a), skellam.pmf(0,h,a), skellam.cdf(-1,h,a)))


def stack_weights(realized, k):
    equal = np.full(k, 1/k)
    if not realized:
        return equal
    density = np.concatenate(realized)
    def objective(w):
        p = density @ w
        delta = w - equal
        return -np.log(p).sum()+2*(delta@delta), -(density/p[:,None]).sum(axis=0)+4*delta
    constraint = {"type":"eq", "fun":lambda w:w.sum()-1, "jac":lambda w:np.ones(k)}
    fit = minimize(objective,equal,jac=True,method="SLSQP",bounds=[(0.,1.)]*k,
        constraints=constraint,options={"ftol":1e-10,"maxiter":1000})
    if not fit.success:
        raise ArithmeticError(fit.message)
    return fit.x/fit.x.sum()


def predictions(features, previous_x, previous_y, previous_goals, base):
    if not previous_y:
        return [base.copy() for name in NAMES[:-1]]
    scaler = StandardScaler().fit(np.concatenate(previous_x))
    x = scaler.transform(np.concatenate(previous_x))
    test = scaler.transform(features)
    labels = np.concatenate(previous_y)
    goals = np.concatenate(previous_goals)
    result = [base]
    for prototype in CLASSIFIERS.values():
        model = clone(prototype).fit(x, labels)
        np.testing.assert_array_equal(model.classes_, [0,1,2])
        p = np.maximum(model.predict_proba(test), 1e-8)
        result.append(p/p.sum(axis=1,keepdims=True))
    for prototype in REGRESSORS.values():
        means = [clone(prototype).fit(x, column).predict(test) for column in goals.T]
        result.append(probabilities(np.column_stack(means)))
    logits = -.5*cdist(test,x,metric="sqeuclidean")/1.5**2
    w = np.exp(logits-logits.max(axis=1,keepdims=True))
    result.append(probabilities((w@goals)/w.sum(axis=1,keepdims=True)))
    return result


def intervals(losses, weeks, family):
    index = np.array([date.fromisocalendar(int(y),int(w),1).toordinal()//7 for y,w in weeks])
    week = index-index.min()
    totals = np.zeros((week.max()+1, losses.shape[1]))
    np.add.at(totals, week, losses)
    size = len(totals)
    rng = np.random.default_rng(20261204)
    starts = rng.integers(size,size=(20000,(size+3)//4))
    ids = ((starts[:,:,None]+np.arange(4))%size).reshape(len(starts),-1)[:,:size]
    counts = np.stack([np.bincount(row,minlength=size) for row in ids])
    sampled = counts@totals
    gains = 100*(1-sampled/sampled[:,[0]])
    return np.quantile(gains,[.025/family,1-.025/family],axis=0).T


def run(folder, observe=None):
    x_history, labels, goals, realized = [], [], [], []
    history, report = defaultdict(list), {}
    family = 6*(len(NAMES)-1)
    for season, fixtures, rows, digest, receipt in baseline_seasons(folder):
        x, obs = design(fixtures,rows,history)
        y = np.array([r["y"] for r in rows])
        np.testing.assert_array_equal(y,1-np.sign(obs[:,0]-obs[:,1]))
        base = np.array([r["p"] for r in rows])
        models = predictions(x,x_history,labels,goals,base)
        p = np.stack(models,axis=1)
        weights = stack_weights(realized,len(models))
        stacked = p[:,0] if not labels else np.einsum("nmc,m->nc",p,weights)
        probs = np.concatenate((p,stacked[:,None,:]),axis=1)
        assert (probs>0).all() and np.allclose(probs.sum(axis=2),1,rtol=0,atol=1e-12)
        weeks = [date.fromisoformat(r["id"][:10]).isocalendar()[:2] for r in rows]
        scores = score_arrays(probs,y,weeks,NAMES,family)
        assert abs(scores[0]["loss"]-receipt["metrics"][0]["loss"])<1e-12
        outcome_p = probs[np.arange(len(y)),:,y]
        ci = intervals(-np.log(outcome_p),weeks,family)
        if observe is not None:
            observe(season, probs, y, weeks, NAMES, [(0, j) for j in range(1, len(NAMES))])
        report[season] = dict(source=len(fixtures),paired=len(y),fixture_sha256=digest,
            sklearn=sklearn.__version__,training_n=sum(map(len,labels)),family_size=family,
            forecast_sha256=hashlib.sha256(probs.astype("<f8").tobytes()).hexdigest(),
            weights=dict(zip(NAMES[:-1],weights)),metrics=scores,
            four_week_interval_pct=dict(zip(NAMES[1:],ci[1:].tolist())))
        x_history.append(x)
        goals.append(obs)
        labels.append(y)
        realized.append(outcome_p[:,:-1])
    return report


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2))
