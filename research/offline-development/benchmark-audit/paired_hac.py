"""Fixture-weighted mean loss differences with calendar-week HAC uncertainty."""
from datetime import date
import numpy as np
from scipy.stats import norm

def compare(loss_difference,weeks,lag=3):
    monday = np.array([date.fromisocalendar(int(y),int(w),1).toordinal()//7 for y,w in weeks])
    index = monday-monday.min()
    counts = np.bincount(index)
    totals = np.bincount(index,weights=loss_difference)
    mean = totals.sum()/counts.sum()
    residual = totals-counts*mean
    meat = residual@residual
    for step in range(1,min(lag+1,len(residual))):
        meat += 2*(1-step/(lag+1))*(residual[step:]@residual[:-step])
    se = np.sqrt(max(0.,meat))/counts.sum()
    assert se>0
    return dict(mean_loss_advantage=mean,standard_error=se,calendar_weeks=len(counts),
                raw_two_sided_p=2*norm.sf(abs(mean/se)))

def holm(records):
    ranked = sorted(records,key=lambda r:r["raw_two_sided_p"])
    maximum = 0.
    for i,record in enumerate(ranked):
        maximum = max(maximum,(len(ranked)-i)*record["raw_two_sided_p"])
        record["holm_p"] = min(1.,maximum)
