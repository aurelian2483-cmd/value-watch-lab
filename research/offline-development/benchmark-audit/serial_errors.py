"""Within-club, within-season diagnostics on signed and squared pre-match scoring errors."""
import json
import sys
from collections import defaultdict
from pathlib import Path
import numpy as np
from head_to_head import baseline_seasons
from paired_hac import holm


def statistics(v):
    centered = v-v.mean(axis=1,keepdims=True)
    norm = np.sum(centered**2,axis=1)
    if np.any(norm==0):
        raise ValueError("Constant residual series")
    n = v.shape[1]
    dw = np.sum(np.diff(centered,axis=1)**2,axis=1)/norm
    q = np.zeros(len(v))
    for lag in (1,2,3):
        rho = np.sum(centered[:,lag:]*centered[:,:-lag],axis=1)/norm
        q += n*(n+2)*rho**2/(n-lag)
    return dw, q


def run(folder):
    rng = np.random.default_rng(20261209)
    report = []
    for season,games,rows,digest,_ in baseline_seasons(folder):
        goals = {"|".join((g["date"],g["team1"],g["team2"])):g["score"]["ft"] for g in games}
        clubs = defaultdict(list)
        for row in rows:
            for t,mu,y in zip(row["id"].split("|")[1:],row["rates"],goals[row["id"]]):
                clubs[t].append((row["id"][:10],(y-mu)/np.sqrt(mu)))
        for team,series in sorted(clubs.items()):
            dates = [d for d,_ in series]
            assert dates==sorted(set(dates)) and len(dates)>=10
            z = np.array([v for _,v in series])
            indices = np.argsort(rng.random((9999,len(z))),axis=1)
            for scale,values in (("signed",z),("squared",z**2)):
                dw,q = statistics(np.vstack([values,values[indices]]))
                for name,stat,extreme in (("durbin_watson",dw[0],abs(dw[1:]-2)>=abs(dw[0]-2)),
                                          ("ljung_box_3",q[0],q[1:]>=q[0])):
                    report.append(dict(season=season,team=team,n=len(z),scale=scale,test=name,value=stat,
                        fixture_sha256=digest,permutation_p=(1+int(extreme.sum()))/10000))
    # Holm sorts valid marginal p-values regardless of whether their null tails are one- or two-sided.
    proxies = [dict(raw_two_sided_p=r["permutation_p"]) for r in report]
    holm(proxies)
    for r,p in zip(report,proxies):
        r["holm_p"] = p["holm_p"]
    return report


if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2))
