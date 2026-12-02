"""Score the earlier jockey residual conditional on venue against going plus draw."""
import json
import sys
from collections import Counter, defaultdict
from itertools import groupby
from pathlib import Path
import numpy as np
from early_position import analyze

def features(races):
    horse = defaultdict(lambda:np.zeros(2))
    jockey = defaultdict(lambda:np.zeros(2))
    offsets,coverage = {},Counter()
    for day,cohort in groupby(races,key=lambda r:r[0]):
        horse_updates = defaultdict(lambda:np.zeros(2))
        jockey_updates = defaultdict(lambda:np.zeros(2))
        for _,rid,race,runners in cohort:
            delta,count = [],[]
            for runner in runners:
                hid,jid = runner["horse_id"],runner["jockey_id"]
                key = (race["venue"],jid)
                known = jid.strip().isdigit() and int(jid)>=0
                total,n = jockey[key] if known else (0,0)
                delta.append(total/(20+n))
                count.append(n)
                pos = (len(runners)-int(runner["result"]))/(len(runners)-1)
                form,starts = horse[hid]
                expected = (form+2.5)/(starts+5)
                horse_updates[hid] += [pos,1]
                if known:
                    jockey_updates[key] += [pos-expected,1]
                else:
                    coverage["missing_jockey_source_entries"] += 1
            offsets[rid] = np.array(delta),np.array(count)
        for key,change in horse_updates.items():
            horse[key] += change
        for key,change in jockey_updates.items():
            jockey[key] += change
    return offsets,coverage

if __name__=="__main__":
    print(json.dumps(analyze(Path(sys.argv[1]),features,"plus_jockey_form","runners_with_prior_jockey_at_venue"),indent=2))
