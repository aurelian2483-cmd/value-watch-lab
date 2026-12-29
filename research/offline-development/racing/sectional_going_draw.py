"""Earlier ground-conditioned stall effects at the first recorded sectional."""
import json
import sys
from collections import Counter,defaultdict
from itertools import groupby
from pathlib import Path

import numpy as np
from early_position import analyze


def features(races):
    history=defaultdict(lambda: np.zeros(2))
    offsets,coverage={},Counter()
    for day,events in groupby(races,key=lambda r:r[0]):
        additions=defaultdict(lambda:np.zeros(2))
        for _,rid,race,field in events:
            stalls=[int(r["draw"]) for r in field]
            order={s:i for i,s in enumerate(sorted(stalls))}
            n=len(stalls)
            values,counts,keys=[],[],[]
            for stall in stalls:
                coarse=(race["venue"],race["config"],race["surface"],race["distance"],3*order[stall]//n)
                fine=coarse+(race["going"],)
                total,count=history[coarse]
                broad=(total+15)/(count+30)
                local_total,local_count=history[fine]
                local=(local_total+30*broad)/(local_count+30)
                values.append(local-broad)
                counts.append(local_count)
                keys.append((coarse,fine))
            offsets[rid]=np.array(values),np.array(counts)
            positions=[r["position_sec1"] for r in field]
            if not all(v.isdigit() for v in positions) or sorted(map(int,positions))!=list(range(1,n+1)):
                coverage["skipped_sectional_races"]+=1
                continue
            coverage["accepted_sectional_races"]+=1
            for pair,pos in zip(keys,positions):
                for key in pair:
                    additions[key]+=[(n-int(pos))/(n-1),1]
        for key,value in additions.items():
            history[key]+=value
    return offsets,coverage


if __name__=="__main__":
    print(json.dumps(analyze(Path(sys.argv[1]),features,"going_draw_sectional","runners_with_prior_context"),indent=2))
