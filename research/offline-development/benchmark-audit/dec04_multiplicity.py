"""Joint multiplicity sensitivity for all 138 football comparisons in this batch."""
import json
import sys
from pathlib import Path

import numpy as np
from scipy.stats import false_discovery_control
import goal_hurdle
import head_to_head
import paired_ratings
import prior_learners
from paired_hac import compare, holm


def run(folder):
    records = []
    for module in (head_to_head, goal_hurdle, prior_learners, paired_ratings):
        def observe(season, p, y, weeks, names, pairs):
            loss = -np.log(p[np.arange(len(y)),:,y])
            for b,c in pairs:
                difference = loss[:,b] - loss[:,c]
                record = dict(report=module.__name__,season=season,base=names[b],challenger=names[c])
                if np.max(np.abs(difference))<1e-12:
                    record.update(numerically_identical=True,raw_two_sided_p=1.,mean_loss_advantage=0.,
                        standard_error=0.)
                else:
                    record.update(compare(difference,weeks))
                records.append(record)
        module.run(folder,observe=observe)
    assert len(records)==138
    holm(records)
    raw = np.array([r["raw_two_sided_p"] for r in records])
    for method in ("bh","by"):
        for record,value in zip(records,false_discovery_control(raw,method=method)):
            record[method+"_adjusted_p"] = value
    return records


if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2))
