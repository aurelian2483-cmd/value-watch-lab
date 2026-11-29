'use strict';
(function (root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.ValueWatchBottleneckLab = api;
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  // Availability is deliberately separated from deployment. These are the
  // repository's current research paths and the evidence needed before a
  // sport-specific Bottleneck challenger can be compared with them.
  const sports = Object.freeze({
    football: {
      label: 'Football', baseline: 'Current-season Poisson / saved forecast',
      bottleneck: 'Recent goal-difference tilt V0', status: 'RETROSPECTIVE_ONLY',
      evidence: '608 reconstructed forecasts; the 2025–26 retrospective holdout has already been inspected and is not a clean confirmation set.',
      next: 'Rebuild the candidate on a new, untouched chronological window and produce timestamped pre-match receipts.'
    },
    racing: {
      label: 'Horse racing', baseline: 'Context/form runner model',
      bottleneck: 'Recent-form tiebreak within 0.5 percentage points', status: 'PAPER_PILOT',
      evidence: 'The inspected November replay recorded 114/206 top-three finishes versus 109/206 for the context baseline. Prospective improvement remains unproven.',
      next: 'Build a field-matched, chronological experiment with confirmed runners and independently checked placings.'
    },
    tennis: {
      label: 'Tennis', baseline: 'ATP/WTA Elo',
      bottleneck: 'Surface and recent-form adjustment', status: 'NOT_IMPLEMENTED',
      evidence: 'Experimental match-winner estimates exist for a small, partial schedule; surface, serve/return history and independent results are incomplete.',
      next: 'Add dated match-level histories and run a surface-aware comparison on a separate chronological evaluation window.'
    },
    nfl: {
      label: 'NFL', baseline: 'K24 Elo with tie prior',
      bottleneck: 'Margin-weighted Elo', status: 'PAPER_PILOT',
      evidence: 'Frozen home Elo and margin-weighted Elo comparisons use archived regular-season finals. Retrospective improvement is inconclusive.',
      next: 'Use a complete season archive with cutoff-safe team and availability features, then evaluate by season.'
    },
    darts: {
      label: 'Darts', baseline: 'D1 Elo',
      bottleneck: 'Regularized Bradley–Terry match winner', status: 'PAPER_PILOT',
      evidence: 'An experimental rating path exists, but many result times are delayed or uncorroborated and the timed fixture crosswalk is limited.',
      next: 'Establish exact match IDs, format and pre-event result histories before comparing a challenger.'
    },
    rugby_union: {
      label: 'Rugby Union · Pro D2', baseline: 'Pro D2 Elo · regulation result',
      bottleneck: 'Capped prior points-margin adjustment', status: 'RETROSPECTIVE_ONLY',
      evidence: 'The 24-match retrospective screen covers one season and one source. The paired log-loss interval crosses zero, and the challenger was worse in one of three rounds. With no time-matched bookmaker benchmark, incremental value is unproven.',
      next: 'Freeze a new window with timestamped inputs and independently checked finals. Other Union competitions have no connected challenger.'
    },
    rugby_league: {
      label: 'Rugby League', baseline: 'No connected model · NRL schedule only',
      bottleneck: 'Not available', status: 'BLOCKED_NO_DATA',
      evidence: 'The NRL replay requires an external result CSV. The calendar cannot supply training or settlement outcomes.',
      next: 'Establish auditable League-specific results, timing and event IDs.'
    },
    basketball: {
      label: 'Basketball', baseline: 'No connected model',
      bottleneck: 'Not available', status: 'BLOCKED_NO_DATA',
      evidence: 'Sports Watch discovery only; no connected event IDs, historical schedule, results or model inputs.',
      next: 'Establish permitted event identity, schedule and historical results before implementing a forecast.'
    },
    cricket: {
      label: 'Cricket', baseline: 'No connected model',
      bottleneck: 'Not available', status: 'BLOCKED_NO_DATA',
      evidence: 'Sports Watch discovery only; no connected event IDs, historical schedule, results or model inputs.',
      next: 'Establish permitted event identity, format, schedule and historical results before implementing a forecast.'
    },
    golf: {
      label: 'Golf', baseline: 'No connected model',
      bottleneck: 'Not available', status: 'BLOCKED_NO_DATA',
      evidence: 'Directory and manual coverage links only; no connected event IDs, results history or model inputs.',
      next: 'Establish permitted tournament and player identity, historical results and round-level inputs before modelling.'
    }
  });

  function forSelection(selection, events = [], statusOf = () => ({code: 'UNAVAILABLE'})) {
    const keys = selection === 'all' ? Object.keys(sports) :
      selection === 'rugby' ? ['rugby_union', 'rugby_league'] :
      Object.hasOwn(sports, selection) ? [selection] : [];
    return keys.map(key => {
      const matches = events.filter(event => {
        if (key === 'rugby_league') return false;
        if (key === 'rugby_union') return event?.sport === 'rugby' && event.model?.name === 'Pro D2 Elo';
        return event?.sport === key;
      });
      const estimates = new Set(matches.filter(event => {
        const probabilities = Array.isArray(event.choices) ? event.choices.map(choice => choice?.probability) : [];
        return event.id && event.model?.name && event.model.validation === 'UNVALIDATED' && statusOf(event)?.code === 'READY' &&
          probabilities.length >= 2 && probabilities.every(p => Number.isFinite(p) && p >= 0 && p <= 1) &&
          Math.abs(probabilities.reduce((sum, p) => sum + p, 0) - 1) < 0.001;
      }).map(event => event.id));
      return { ...sports[key], key, baselineEstimateCount: estimates.size,
        bottleneckEstimate: null, bottleneckStar: false };
    });
  }

  function footballPaperPairs(data, now = Date.now()) {
    const vector = p => Array.isArray(p) && p.length === 3 &&
      p.every(x => Number.isFinite(x) && x >= 0 && x <= 1) &&
      Math.abs(p.reduce((sum, x) => sum + x, 0) - 1) < 1e-8;
    return Object.values(data || {}).filter(row => {
      const start = Date.parse(row?.kickoff_utc), captured = Date.parse(row?.captured_at_utc);
      const league = row?.league ?? 'PL';
      const code = {PL:'PL', E1:'ELC'}[league];
      return code && typeof row?.home === 'string' && typeof row?.away === 'string' &&
        row.baseline_model === 'FOOTBALL_DATA_VENUE_POISSON_V1' &&
        row.challenger_model === 'BOTTLENECK_' + code + '_RECENT_GOAL_DIFF_PILOT_V1' &&
        captured <= now && start - captured >= 300000 &&
        /^[a-f0-9]{64}$/.test(row.source_sha256 || '') &&
        /^https:\/\/api\.football-data\.org\/v4\/competitions\/(?:PL|ELC)\/matches\?season=\d{4}$/.test(row.source) && row.source.includes('/competitions/' + code + '/') &&
        vector(row.baseline) && vector(row.challenger);
    }).sort((a, b) => {
      const first = Date.parse(a.kickoff_utc), second = Date.parse(b.kickoff_utc);
      const archived = first <= now, otherArchived = second <= now;
      if (archived !== otherArchived) return archived ? 1 : -1;
      return archived ? second - first : first - second;
    });
  }

  function scoreFootballPairs(pairs, finals, now = Date.now()) {
    const key = (league, home, away, start) =>
      JSON.stringify([league, home.trim().toLowerCase(), away.trim().toLowerCase(), Date.parse(start)]);
    const results = new Map();
    for (const final of finals) {
      if (final.result_verification !== 'TWO_PUBLISHER_RESULT_CORROBORATED') continue;
      const id = key(final.league, final.home, final.away, final.startUTC);
      const score = [final.score_home, final.score_away];
      if (!results.has(id)) results.set(id, score);
      else if (JSON.stringify(results.get(id)) !== JSON.stringify(score)) results.set(id, null);
    }
    const stats = {scored:0, pending:0, unmatched:0, disagreements:0,
      baseline:{correct:0, brier:0, logLoss:0}, challenger:{correct:0,brier:0,logLoss:0}};
    const leaders = vector => vector.flatMap((p,i) => Math.max(...vector) - p < 1e-12 ? [i] : []);
    const rows = pairs.map(pair => {
      const id = key(pair.league ?? 'PL', pair.home, pair.away, pair.kickoff_utc);
      const score = results.get(id);
      if (!score || Date.parse(pair.kickoff_utc) + 10800000 > now) {
        const status = Date.parse(pair.kickoff_utc) + 10800000 > now ? 'pending' : 'unmatched';
        stats[status]++;
        return {pair,status};
      }
      const actual = score[0] === score[1] ? 1 : score[0] > score[1] ? 0 : 2;
      stats.scored++;
      if (String(leaders(pair.baseline)) !== String(leaders(pair.challenger))) stats.disagreements++;
      for (const model of ['baseline','challenger']) {
        const p = pair[model], choices = leaders(p);
        stats[model].correct += Number(choices.length === 1 && choices[0] === actual);
        stats[model].brier += p.reduce((sum,x,i) => sum + (x - Number(i === actual)) ** 2,0);
        stats[model].logLoss -= Math.log(Math.max(p[actual],1e-15));
      }
      return {pair,status:'scored',score};
    });
    return {stats,rows};
  }

  function racingPaperPair(forecast) {
    const cutoff = [forecast.generated_at_utc,forecast.startUTC].map(value => value?.slice(0,10)).sort()[0];
    if (!/^\d{4}-\d{2}-\d{2}$/.test(cutoff || '') || !Array.isArray(forecast.runners)) return null;
    const ranked = [...forecast.runners].sort((a,b) => b.model_probability - a.model_probability ||
      (a.horse_id < b.horse_id ? -1 : a.horse_id > b.horse_id ? 1 : 0));
    const baseline = ranked[0];
    if (!baseline) return null;
    const close = ranked.filter(runner => baseline.model_probability - runner.model_probability <= .005);
    let challenger = null, best = -Infinity;
    for (const runner of close) {
      const prior = (runner.context_features?.history || []).filter(row =>
        /^\d{4}-\d{2}-\d{2}$/.test(row.date) && row.date < cutoff)
        .sort((a,b) => b.date.localeCompare(a.date))[0];
      const value = prior?.finish_percentile;
      if (!Number.isFinite(value) || value < 0 || value > 1) return null;
      if (value > best) { challenger = runner; best = value; }
    }
    return {baseline,challenger,contenders:close.length};
  }

  function dartsPaperModel(results, observedAt) {
    // Date-only results enter from strictly earlier dates in this snapshot.
    const day = observedAt.slice(0,10);
    const prior = results.filter(row => row.played_at.slice(0,10) < day);
    const ratings = new Map(), counts = new Map(), opponents = new Map();
    for (const row of prior) {
      const a = row.player_a.id, b = row.player_b.id;
      for (const [player,opponent] of [[a,b],[b,a]]) {
        ratings.set(player,0);
        counts.set(player,(counts.get(player) || 0) + 1);
        if (!opponents.has(player)) opponents.set(player,new Set());
        opponents.get(player).add(opponent);
      }
    }
    const sigmoid = x => 1 / (1 + Math.exp(-x));
    const step = 1 / (1 + Math.max(0,...counts.values()) / 2);
    for (let iteration = 0; iteration < 100; iteration++) {
      const gradient = new Map([...ratings].map(([player,rating]) => [player,-rating]));
      for (const row of prior) {
        const a = row.player_a.id, b = row.player_b.id;
        const residual = Number(row.winner_id === a) - sigmoid(ratings.get(a)-ratings.get(b));
        gradient.set(a,gradient.get(a)+residual);
        gradient.set(b,gradient.get(b)-residual);
      }
      for (const [player,value] of gradient) ratings.set(player,ratings.get(player)+step*value);
    }
    return (a,b) => {
      const countsForPair = [counts.get(a) || 0,counts.get(b) || 0];
      if (a === b || countsForPair.some(count => count < 8)) return {counts:countsForPair,probability:null};
      const visited = new Set([a]), queue = [a];
      for (const player of queue) for (const opponent of opponents.get(player)) {
        if (!visited.has(opponent)) { visited.add(opponent); queue.push(opponent); }
      }
      return {counts:countsForPair,probability:visited.has(b) ? sigmoid(ratings.get(a)-ratings.get(b)) : null};
    };
  }

  return Object.freeze({ forSelection, footballPaperPairs, scoreFootballPairs, racingPaperPair, dartsPaperModel });
});
