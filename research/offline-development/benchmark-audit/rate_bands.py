"""Prior-season total-rate bands for football residual scale and paired weekly ranks."""
import json
import sys
from datetime import date
from pathlib import Path
import numpy as np
from scipy.special import ndtr
from scipy.stats import ansari, fligner, friedmanchisquare, rankdata
from head_to_head import baseline_seasons
from influence_margin import regression
from margin_law import paired
from opponent_strength import blocks, score_arrays
from paired_hac import holm

NAMES = ["source_recent_form","constant_residual_scale","rate_residual_scale","tertile_scale","half_tertile"]
PAIRS = [(0,3),(0,4),(1,3),(2,3)]


def fit(x,z):
    mean = regression(x,z)
    e = z-x@mean
    variance = e@e/len(e)
    cut = np.quantile(x[:,2],[1/3,2/3])
    groups = [e[np.searchsorted(cut,x[:,2])==j] for j in range(3)]
    medians = [float(np.median(g)) for g in groups]
    centered = [g-m for g,m in zip(groups,medians)]
    # Shrink each band's second moment toward the common variance with 24 prior fixtures.
    band_var = np.array([(g@g+24*variance)/(len(g)+24) for g in groups])
    d = dict(training=len(z), cuts=cut.tolist(), sizes=[len(g) for g in groups],medians=medians,
             scales=np.sqrt(band_var).tolist(), tied_centered_outer=int(len(centered[0])+len(centered[2])-len(np.unique(np.r_[centered[0],centered[2]]))))
    for name,res in [("fligner",fligner(*groups)),("ansari",ansari(centered[0],centered[2]))]:
        d[name]=dict(statistic=float(res.statistic), raw_two_sided_p=res.pvalue)
    return mean,variance,regression(x,e**2),cut,band_var,d


def weekly(loss,weeks):
    ix = {}
    for i,w in enumerate(weeks):
        ix.setdefault(w,[]).append(i)
    scores=np.array([loss[idx,:3].mean(axis=0) for idx in ix.values()])
    ranks=rankdata(scores,axis=1)
    test=friedmanchisquare(*scores.T)
    return dict(weeks=len(scores),methods=NAMES[:3],mean_ranks=ranks.mean(axis=0).tolist(),
                statistic=test.statistic,raw_two_sided_p=test.pvalue)


def run(folder):
    training,labels,out=[],[],{}
    prior=json.loads(Path(__file__).with_name("influence_margin_results.json").read_text())
    for season,games,rows,digest,receipt in baseline_seasons(folder):
        base=np.array([r["p"] for r in rows])
        h,a=np.array([r["rates"] for r in rows]).T
        x=np.column_stack([np.ones(len(h)),h-a,h+a])
        p=[base]
        d=dict(training=0)
        if training:
            coef,common,linear,cut,band,d=fit(np.vstack(training),np.concatenate(labels))
            mean=h-a+np.sqrt(h+a)*(x@coef)
            for v in [common,x@linear,band[np.searchsorted(cut,h+a)]]:
                sd=np.sqrt((h+a)*np.clip(v,.25,4))
                home,away=ndtr((mean-.5)/sd),ndtr((-.5-mean)/sd)
                p.append(np.column_stack([home,1-home-away,away]))
        else:
            p.extend([base]*3)
        p=np.stack([*p,(base+p[-1])/2],axis=1)
        y=np.array([r["y"] for r in rows])
        weeks=[date.fromisoformat(r["id"][:10]).isocalendar()[:2] for r in rows]
        assert np.all(p>0) and np.allclose(p.sum(axis=2),1)
        metrics=score_arrays(p,y,weeks,NAMES,24)
        assert digest==prior[season]["fixture_sha256"]
        for k in range(3):
            assert abs(metrics[k]["loss"]-prior[season]["metrics"][k]["loss"])<1e-12
        loss=-np.log(p[np.arange(len(y)),:,y])
        contrasts={NAMES[j]+"_vs_"+NAMES[i]:dict(hac=paired(loss[:,i]-loss[:,j],weeks),
                   intervals_pct=blocks(p[:,[i,j]],y,weeks,24)) for i,j in PAIRS}
        if training:
            d["friedman"]=weekly(loss,weeks)
        out[season]=dict(fixture_sha256=digest,metrics=metrics,contrasts=contrasts,diagnostics=d)
        goals={"|".join([g["date"],g["team1"],g["team2"]]):np.subtract(*g["score"]["ft"]) for g in games}
        labels.append((np.array([goals[r["id"]] for r in rows])-(h-a))/np.sqrt(h+a))
        training.append(x)
    holm([c["hac"] for r in out.values() for c in r["contrasts"].values()])
    holm([r["diagnostics"][k] for r in out.values() if r["diagnostics"]["training"] for k in ["fligner","ansari","friedman"]])
    return out


if __name__=="__main__":
    print(json.dumps(run(Path(sys.argv[1])),indent=2,allow_nan=False))
