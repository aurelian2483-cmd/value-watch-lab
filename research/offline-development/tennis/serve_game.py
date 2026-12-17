"""Use delayed service and return tallies to adjust inspected ATP Elo forecasts."""
import csv
import json
import sys
from collections import Counter, defaultdict, deque
from datetime import timedelta
from itertools import groupby
from pathlib import Path

import numpy as np
from scipy.special import expit, logit

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent))
from tennis import replay

NAMES = ["global_elo", "prior_service_points", "prior_advantage_hold"]


def totals(row):
    values = []
    for side in ("w", "l"):
        fields = [row[side+"_"+k] for k in ("svpt", "1stIn", "1stWon", "2ndWon")]
        if not all(v.isdigit() for v in fields):
            return None
        served, first, won1, won2 = map(int,fields)
        if not (served > 0 and 0 <= won1 <= first <= served and 0 <= won2 <= served-first):
            return None
        values.append((won1+won2, served))
    return values


def hold(p):
    q = 1-p
    return p**4*(1+4*q+10*q*q) + 20*p**3*q**3 * p*p/(p*p+q*q)


def run(folder, alternatives=None, observe=None):
    names = NAMES + list(alternatives or {})
    rows, _ = replay.load(folder)
    forecasts = replay.predict(rows,first_scored=2018)
    allowed = {r[1] for r in rows}
    observation = {}
    for name in json.loads((HERE/"sources.json").read_text()):
        with (folder/name).open(encoding="utf-8-sig",newline="") as f:
            for row in csv.DictReader(f):
                match = (row["tourney_id"],row["match_num"])
                if match in allowed:
                    assert match not in observation
                    observation[match] = totals(row)
    assert observation.keys() == allowed
    refs = json.loads((HERE/"results.json").read_text())["development"]
    pending, active = deque(), deque()
    ledger = defaultdict(lambda:np.zeros(4,dtype=int))
    report, samples, audit = {}, defaultdict(list), defaultdict(Counter)
    iters = {year:iter(cohort) for year,cohort in forecasts.items()}
    for day,group in groupby(rows,key=lambda r:r[0]):
        while pending and pending[0][0]+timedelta(days=42)<=day:
            past, updates = pending.popleft()
            for player, change in updates.items():
                ledger[player] += change
            active.append((past,updates))
        while active and (day-active[0][0]).days>730:
            _, expired = active.popleft()
            for player,change in expired.items():
                ledger[player] -= change
        updates = defaultdict(lambda:np.zeros(4,dtype=int))
        counts = audit[day.year]
        for _,key,_,w,l in group:
            first,second = sorted((w,l))
            stamp,won,model = next(iters[day.year])
            assert (stamp,won) == (day,first==w)
            probabilities = [model[0]]*len(names)
            a,b = ledger[first],ledger[second]
            assert (a>=0).all() and (b>=0).all()
            p,q = .62,.62
            if a[1]>0 and b[1]>0:
                def service(server,receiver):
                    own = (62+server[0])/(100+server[1])
                    against = (62+receiver[2])/(100+receiver[3])
                    return .5*(own+against)
                p,q = service(a,b),service(b,a)
                probabilities = [model[0],expit(logit(model[0])+logit(p)-logit(q)),
                    expit(logit(model[0])+.5*(logit(hold(p))-logit(hold(q))))]
                for transform in (alternatives or {}).values():
                    probabilities.append(expit(logit(model[0])+.5*(logit(transform(p))-logit(transform(q)))))
                counts["both_players_with_prior_points"] += 1
            if observe is not None:
                observe(day,key,first==w,p,q)
            counts["paired"] += 1
            samples[day.year].append((day,won,probabilities))
            if observation[key] is None:
                counts["unusable_stat_rows"] += 1
                continue
            (ww,ws),(lw,ls) = observation[key]
            counts["usable_stat_rows"] += 1
            updates[w] += [ww,ws,lw,ls]
            updates[l] += [lw,ls,ww,ws]
        pending.append((day,updates))
    for year,sample in samples.items():
        assert next(iters[year],None) is None
        if year>=2021:
            family = 4*(len(names)-1+len(alternatives or {}))
            r = replay.metrics(sample,year,names,family)
            if alternatives:
                paired = [(d,y,[v[2],*v[len(NAMES):]]) for d,y,v in sample]
                r["versus_plugin_hold"] = replay.metrics(paired,year,[names[2],*alternatives],family)["models"]
            assert abs(r["models"]["global_elo"]["log_loss"]-refs[str(year)]["models"]["global_elo"]["log_loss"])<1e-12
            report[year] = r
    return dict(development=report,coverage=audit)


if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2))
