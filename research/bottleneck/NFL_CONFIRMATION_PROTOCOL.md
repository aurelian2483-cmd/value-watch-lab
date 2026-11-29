# NFL margin-weighted Elo confirmation

Frozen specification, 29 November 2026. Research only.

- Compare the archived home Elo and margin-weighted Elo algorithms as written in
  the [offline NFL replay](https://github.com/aurelian2483-cmd/value-watch-lab/blob/research/offline-catalogue-replay-20261125/research/offline-development/nfl/replay_nfl.py).
  Preserve the home adjustment, neutral-site handling, tie prior, season
  regression and two-calendar-day result embargo. Select neither a rest
  adjustment nor a pooled variant for this comparison.
- Warm up from the pinned FiveThirtyEight archive. Its SHA-256 is
  `af16cf3c5848393057fad07feea278f0a85ab7b57ddbfe42ed96b5c80e7d519d`.
  Its last complete regular season is 2020. The 2017–20 scores are development evidence.
- Candidate confirmation cohort is the 2021 regular season, subject to source
  provenance, reuse terms and a documented inspection check. Pin the source
  before evaluation. Require 272 unique games, 32 teams and 17 games per team,
  including neutral-site indicators and finals. Resolve team identifiers against
  the warm-up archive before scoring. If the cohort is ineligible, record the
  reason before opening a replacement cohort.
- Evaluate home win, tie and away win including overtime on the same games for
  both methods. Use mean multiclass log loss as primary metric and report
  Brier score and top-choice accuracy separately. Report candidate minus
  baseline, relative log-loss reduction and a 95% paired interval using
  calendar-week blocks. Treat an interval including zero as inconclusive.
- Keep the result offline. Record coverage, exclusions, source and code pins.
  No new confirmation outcomes were retrieved when writing this specification.
