#!/usr/bin/env bash
# One auditable collection cycle, shared by ordinary and bounded active sessions.
set -euo pipefail
: "${HORSE_SESSION_CYCLE:?Cycle identifier required}"
if [[ ! "$HORSE_SESSION_CYCLE" =~ ^cycle-[0-9]{2}$ ]]; then exit 2; fi
snapshot_dir="/tmp/horse-session/$HORSE_SESSION_CYCLE"
retain_cycle() { mkdir -p "$snapshot_dir"; if [ -d /tmp/horse-research ]; then cp -a /tmp/horse-research/. "$snapshot_dir/"; fi; }
trap retain_cycle EXIT
publish() {
  if ! git diff --cached --quiet; then
    git commit -m "$1"
    for attempt in 1 2 3; do
      git fetch origin main
      if ! git rebase origin/main; then
        mapfile -t conflicts < <(git diff --name-only --diff-filter=U)
        if (( ${#conflicts[@]} == 0 )); then return 1; fi
        for path in "${conflicts[@]}"; do
          case "$path" in
            racing-future-data.json|racing-future-coverage.json) ;;
            *) return 1 ;;
          esac
        done
        # Preserve the independently published schedule as a pair.
        git restore --source=origin/main --staged --worktree -- racing-future-data.json racing-future-coverage.json
        GIT_EDITOR=true git rebase --continue
      fi
      if git push origin HEAD:main; then return 0; fi
    done
    return 1
  fi
}
git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
python scripts/discover_horse_races.py
python scripts/enrich_horse_runners.py
future_refreshed=0
if python scripts/collect_future_racing.py; then
  future_refreshed=1
  python scripts/discover_horse_races.py --include-tomorrow racing-future-data.json
else
  echo "::warning::Future source refresh failed; retained existing future snapshot"
fi
python scripts/archive_horse_markets.py
python scripts/horse_reference_baseline.py
python scripts/horse_secondary_source.py
python scripts/horse_model_pipeline.py
python scripts/horse_context_pipeline.py
python scripts/horse_challenger.py
HORSE_EVIDENCE_ARTIFACT_PREFIX="$HORSE_SESSION_CYCLE" python scripts/preserve_horse_evidence.py
for feed in racing-research-data horse-model-data horse-challenger-data horse-context-data horse-predictions-data; do cp "/tmp/horse-research/$feed.json" "$feed.json"; git add -- "$feed.json"; done
for archive in horse-challenger horse-evidence-receipts horse-context-archive horse-context-results horse-market-archive horse-reference-archive horse-form-archive horse-results horse-secondary-results; do
  if [ -d "research/$archive" ]; then git add -- "research/$archive"; fi
done
if [[ "$future_refreshed" == 1 ]]; then
  git add -- racing-future-data.json racing-future-coverage.json
fi
publish "Refresh racecards and racing forecasts"
python scripts/collect_racing_community.py
git add -- racing-research/source-observations.json
publish "Refresh source-linked published racing selections"
