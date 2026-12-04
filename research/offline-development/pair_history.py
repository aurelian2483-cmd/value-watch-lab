"""Pre-event residual adjustment for repeated pairings on inspected archives."""
from collections import defaultdict, deque
from datetime import timedelta

import numpy as np


class PairHistory:
    def __init__(self, delay):
        if delay < 1:
            raise ValueError("Result delay must be at least one day")
        self.delay = timedelta(days=delay)
        self.pending = deque()
        self.history = defaultdict(list)
        self.day = None

    def advance(self, day):
        if self.day is not None and day < self.day:
            raise ValueError("Forecast dates must be nondecreasing")
        self.day = day
        while self.pending and self.pending[0][0] + self.delay <= day:
            past, pair, context, residual = self.pending.popleft()
            self.history[pair].append((past, context, residual))

    def forecast(self, first, second, context, base):
        pair = tuple(sorted((first, second)))
        base = np.asarray(base)
        total = np.zeros((2, len(base)))
        mass = np.zeros(2)
        counts = [0, 0]
        for past, previous_context, residual in self.history.get(pair, ()):
            age = (self.day - past).days
            if age > 730:
                continue
            weight = 2 ** (-age / 365)
            oriented = residual if first == pair[0] else residual[::-1]
            for j in range(2 if previous_context == context else 1):
                total[j] += weight * oriented
                mass[j] += weight
                counts[j] += 1
        forecasts = [base]
        for j, count in enumerate(counts):
            if count:
                weights = base * np.exp(2 * total[j] / (8 + mass[j]))
                forecasts.append(weights / weights.sum())
            else:
                forecasts.append(base.copy())
        return forecasts, counts

    def observe(self, first, second, context, base, outcome):
        pair = tuple(sorted((first, second)))
        residual = np.eye(len(base))[outcome] - base
        canonical = residual if first == pair[0] else residual[::-1]
        self.pending.append((self.day, pair, context, canonical))


def support(p, labels, counts):
    """Descriptive gains use each subgroup's own baseline loss denominator."""
    loss = -np.log(p[np.arange(len(labels)), :, labels])
    counts = np.asarray(counts)
    result = {}
    for j, name in enumerate(("any_meeting", "matching_context"), 1):
        supported = counts[:, j - 1] > 0
        np.testing.assert_array_equal(p[~supported, j], p[~supported, 0])
        groups = {}
        for label, mask in (("supported", supported), ("no_prior", ~supported)):
            groups[label] = dict(n=int(mask.sum()), gain_pct=None)
            if mask.any():
                groups[label]["gain_pct"] = 100 * (1 - loss[mask, j].sum() / loss[mask, 0].sum())
        groups["changed"] = int((p[:, j] != p[:, 0]).any(axis=1).sum())
        candidate = p[:, j]
        groups["mean_entropy_nats"] = -np.mean(np.sum(candidate * np.log(candidate), axis=1))
        groups["base_mean_entropy_nats"] = -np.mean(np.sum(p[:, 0] * np.log(p[:, 0]), axis=1))
        groups["mean_kl_base_to_candidate_nats"] = np.mean(np.sum(p[:, 0] * np.log(p[:, 0] / candidate), axis=1))
        result[name] = groups
    return result
