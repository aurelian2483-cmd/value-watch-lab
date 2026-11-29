"""Offline Bottleneck candidates. Inputs must come from matched, pre-event receipts."""

import math


def _nudge(vector, first, last, amount):
    if (len(vector) != last + 1 or not all(math.isfinite(p) and 0 < p < 1 for p in vector)
            or not math.isclose(sum(vector), 1) or not math.isfinite(amount)):
        raise ValueError("A complete baseline probability vector is required")
    # Move probability only between the two participants, preserving any tie prior.
    shift = min(vector[last] * 0.5, max(-vector[first] * 0.5, amount))
    result = list(vector)
    result[first] += shift
    result[last] -= shift
    return result


def nfl_margin(baseline, home, away, cutoff):
    """Inputs are score margins paired with timestamps of observed finals."""
    samples = [sorted((seen, margin) for seen, margin in history if seen < cutoff)[-5:]
               for history in (home, away)]
    if any(len(sample) < 5 for sample in samples):
        return None
    home_margin, away_margin = [sum(margin for _, margin in sample) / 5 for sample in samples]
    shift = max(-0.04, min(0.04, (home_margin - away_margin) * 0.002))
    return _nudge(baseline, 0, 2, shift)


def darts_leg_form(baseline, first, second, cutoff):
    """Inputs are normalized leg margins for comparable formats, with observed final timestamps."""
    samples = [sorted((seen, margin) for seen, margin in history if seen < cutoff)[-8:]
               for history in (first, second)]
    if any(len(sample) < 8 for sample in samples):
        return None
    if any(not -1 <= margin <= 1 for sample in samples for _, margin in sample):
        raise ValueError("Leg margins must be normalized")
    first_margin, second_margin = [sum(margin for _, margin in sample) / 8 for sample in samples]
    shift = max(-0.04, min(0.04, (first_margin - second_margin) * 0.04))
    return _nudge(baseline, 0, 1, shift)


def racing_recent_form(forecast):
    """Use the latest pre-race form percentile to separate close context weights."""
    cutoff = min(forecast['generated_at_utc'][:10], forecast['startUTC'][:10])
    runners = sorted(forecast['runners'], key=lambda runner: (-runner['model_probability'], runner['horse_id']))
    if not runners:
        return None
    leader = runners[0]
    close = [runner for runner in runners
             if leader['model_probability'] - runner['model_probability'] <= 0.005]
    latest = []
    for runner in close:
        past = [row for row in runner['context_features']['history'] if row['date'] < cutoff]
        if not past:
            return None
        latest.append(max(past, key=lambda row: row['date'])['finish_percentile'])
    return close[max(range(len(close)), key=latest.__getitem__)]['horse_id']
