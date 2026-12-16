"""Join the original catalogue inventory to the cumulative development evidence."""
import csv
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
NUMERICAL = {"numerical-linear-algebra", "numerical-quadrature", "numerical-interpolation",
    "numerical-optimisation", "numerical-ode", "operations-research"}
NEXT = {
    "normal-inverse-gaussian":"Compare a standardized normal-inverse-Gaussian margin law with the earlier normal and skew-normal fits on identical football fixtures.",
    "fundamental-matrix":"Compare absorbing-chain tennis service-game duration and hold probabilities with existing game recursion at prior-only serve probabilities. Assess availability of observed game points.",
    "inverse-gaussian-duration":"Compare a fitted positive winning-time law against the empirical and lognormal distributions in the same archived race contexts.",
}


def rows(name,key):
    with (HERE/name).open(newline="") as f:
        data = list(csv.DictReader(f))
    out = {r[key]:r for r in data}
    assert len(out)==len(data)
    return out


def review():
    entries = rows("inventory.csv","id")
    tested = rows("method-evidence.csv","catalogue_id")
    gaps = rows("missing-evidence.csv","catalogue_id")
    assert len(entries)==286 and tested.keys() <= entries.keys() and gaps.keys() <= entries.keys()
    assert not tested.keys() & gaps.keys()
    for key,r in entries.items():
        family,role = r["family"],r["role"]
        ref = ""
        if key in tested:
            state, action = "development_evidence", tested[key]["observed_role"]
            ref = tested[key]["offline_evidence"]
            assert all((HERE/path).is_file() for path in ref.split("|")), key
        elif key in gaps:
            state, action = "missing_evidence", gaps[key]["development_archive_limitation"]
            ref = "missing-evidence.csv"
        elif key in NEXT:
            state, action = "identified_development_test", NEXT[key]
        elif role == "decision" or key in {"ev","bellman-policy"}:
            state, action = "decision_only", "Requires a specified action and utility or policy. Standalone forecast loss has no decision target."
        elif family in NUMERICAL:
            state, action = "supporting_computation", "Specify a consuming model, numerical reference and tolerance, then compare accuracy and downstream forecast sensitivity."
        elif family == "network-science" and key not in {"pagerank","hits-hub-authority"}:
            state, action = "supporting_computation", "Define a dated sport graph and meaningful edge costs before testing a downstream predictor."
        elif role == "diagnostic":
            state, action = "assessment_to_specify", "Specify an aligned forecast, residual or feature series and the assessment estimand using the listed inputs."
        elif role in {"framework","feature-transformation"}:
            state, action = "pipeline_to_specify", "Specify the input series, cutoff, consuming baseline and ablation before a forecast comparison."
        else:
            state, action = "unassessed_application", "Check the listed input dependencies for the proposed sport and specify the output and chronological comparison."
        yield [key,role,family,r["sports"],state,action,ref]


if __name__=="__main__":
    writer = csv.writer(sys.stdout,lineterminator="\n")
    writer.writerow(["catalogue_id","role","family","sports","current_testability","application_or_gap","evidence_path"])
    writer.writerows(review())
