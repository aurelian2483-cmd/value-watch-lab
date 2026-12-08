"""Development-only discrimination and paired classification diagnostics for the locked finalist."""
import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
from scipy.stats import binomtest
from head_to_head import baseline_seasons
from paired_hac import holm
from six_seasons import run as finalist_replay


class RankedScores:
    def __init__(self, labels, scores):
        self.order = np.argsort(-scores, kind="stable")
        self.labels = labels[self.order]
        sorted_scores = scores[self.order]
        self.starts = np.r_[0, np.flatnonzero(np.diff(sorted_scores)) + 1]

    def metrics(self, weights):
        w = weights[:, self.order]
        positives = np.add.reduceat(w * self.labels, self.starts, axis=1)
        negatives = np.add.reduceat(w * (1 - self.labels), self.starts, axis=1)
        tp = positives.cumsum(axis=1)
        fp = negatives.cumsum(axis=1)
        npos, nneg = tp[:, -1], fp[:, -1]
        assert (npos > 0).all() and (nneg > 0).all()
        auc = (positives * (nneg[:, None] - fp + .5 * negatives)).sum(axis=1) / (npos*nneg)
        precision = np.divide(tp, tp+fp, out=np.zeros_like(tp, dtype=float), where=tp+fp>0)
        ap = (positives * precision).sum(axis=1) / npos
        return np.stack([auc, ap], axis=1)


def summarize(p, y, weeks):
    n = len(y)
    ranks = [[RankedScores(y == k, model[:, k]) for k in range(3)] for model in p]
    correct = np.array([v.argmax(axis=1) == y for v in p])

    def calc(weights):
        by_class = np.array([[rank.metrics(weights) for rank in group] for group in ranks])
        macro = np.moveaxis(by_class.mean(axis=1), 1, 0)
        accuracy = weights @ correct.T / weights.sum(axis=1)[:, None]
        metrics = np.concatenate([macro, accuracy[:, :, None]], axis=2)
        return by_class, metrics

    by_class, point = calc(np.ones((1, n), dtype=int))
    weeks = np.array(weeks) - min(weeks)
    length = int(weeks.max()) + 1
    rng = np.random.default_rng(81208)
    diffs = []
    for _ in range(100):
        starts = rng.integers(length, size=(100, (length+3)//4))
        draws = ((starts[:, :, None] + np.arange(4)) % length).reshape(100, -1)[:, :length]
        counts = np.array([np.bincount(row, minlength=length) for row in draws])
        _, vals = calc(counts[:, weeks])
        diffs.extend(vals[:, 1] - vals[:, 0])
    bounds = np.quantile(diffs, [.025/18, 1-.025/18], axis=0)
    a = int(np.sum(correct[0] & ~correct[1]))
    b = int(np.sum(correct[1] & ~correct[0]))
    return dict(class_order=["home", "draw", "away"], class_counts=np.bincount(y).tolist(),
                model_order=["source_recent_form", "locked_finalist"], class_auc_ap=by_class[:, :, 0].tolist(),
                metrics=["macro_auc", "macro_ap", "accuracy"], values=point[0].tolist(),
                paired_delta=(point[0, 1]-point[0, 0]).tolist(), adjusted_four_week_bounds=bounds.T.tolist(),
                mcnemar=dict(base_only=a, finalist_only=b,
                             raw_two_sided_p=binomtest(b, a+b).pvalue if a+b else 1.))


def run(folder):
    archived = json.loads(Path(__file__).with_name("results.json").read_text())["development"]
    report = {}
    for season, fixtures, rows, digest, _ in baseline_seasons(folder):
        locked = {r["id"].split("|", 1)[1]: r for r in finalist_replay("inspected", fixtures)}
        assert len(locked) == len(rows)
        y = np.array([r["y"] for r in rows])
        assert all(locked[r["id"]]["winner_index"] == r["y"] for r in rows)
        base = np.array([r["p"] for r in rows])
        challenger = np.array([locked[r["id"]]["forecasts"][3] for r in rows])
        ref = archived[season+"-complete" if season == "2025-26" else season]["metrics"]
        losses = [-np.log(p[np.arange(len(rows)), y]).mean() for p in (base, challenger)]
        np.testing.assert_allclose(losses, [ref[i]["loss"] for i in (0, 1)], atol=1e-12, rtol=0)
        weeks = [date.fromisoformat(r["id"][:10]).toordinal() for r in rows]
        item = summarize((base, challenger), y, [(d-1)//7 for d in weeks])
        report[season] = dict(fixture_sha256=digest, n=len(rows), mean_log_losses=losses, **item)
    holm([r["mcnemar"] for r in report.values()])
    return report


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1])), indent=2))
