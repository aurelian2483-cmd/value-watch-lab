'use strict';
const fs = require('node:fs');
const path = require('node:path');
const audit = require('../research-audit-core.js');

const bttsMethods = ['league', 'venue_poisson', 'skybet', 'betfair_sb_uk'];
const goalMethods = ['league', 'skybet', 'paddypower', 'williamhill'];
const fixtureKey = (home, away, kickoff) =>
  JSON.stringify([home.trim().toLowerCase(), away.trim().toLowerCase(), Date.parse(kickoff)]);

function score(capture, finals, now = Date.now()) {
  const goals = capture.market === 'REGULATION_TIME_TOTAL_GOALS_2_5';
  const methods = goals ? goalMethods : bttsMethods;
  const books = methods.slice(goals ? 1 : 2);
  const totals = Object.fromEntries(methods.map(method => [method, {correct: 0, brier: 0, log_loss: 0}]));
  const ordered = [...capture.fixtures].sort((a, b) =>
    Date.parse(a.checked_at_utc) - Date.parse(b.checked_at_utc));
  const accepted = new Set();
  const rows = ordered.flatMap(fixture => {
    const {home, away, kickoff, event_id} = fixture;
    const row = {home, away, kickoff, event_id};
    const start = Date.parse(kickoff);
    const captured = Date.parse(fixture.checked_at_utc);
    const baseline = fixture.totals_2_5_paper_trial?.baseline;
    const estimates = goals ? {league: baseline?.probability_over} : fixture.btts_paper_trial?.model_estimates;
    const markets = goals ? fixture.totals_2_5_market_benchmarks : fixture.btts_market_benchmarks;
    const probabilityField = goals ? 'probability_over' : 'probability_yes';
    const probabilities = {...estimates, ...Object.fromEntries(books.map(book =>
      [book, markets?.[book]?.[probabilityField]]))};
    if (!(captured < start && captured <= now) ||
        !methods.every(method => Number.isFinite(probabilities[method]) &&
          probabilities[method] > 0 && probabilities[method] < 1) ||
        !books.every(book => Date.parse(markets[book].observed_at_utc) <= captured)) {
      return [{...row, status: 'ineligible_capture'}];
    }
    const captureKey = JSON.stringify([event_id, start]);
    if (accepted.has(captureKey)) return [];
    accepted.add(captureKey);
    if (start >= now) return [{...row, status: 'pending_kickoff'}];
    const key = fixtureKey(home, away, kickoff);
    const matches = finals.filter(final => final.league === 'PL' &&
      fixtureKey(final.home, final.away, final.startUTC) === key);
    const scores = new Set(matches.map(final => JSON.stringify([final.score_home, final.score_away])));
    if (scores.size !== 1) return [{...row, status: scores.size ? 'conflicting_final' : 'awaiting_verified_final'}];
    const final = matches[0];
    const actual = Number(goals ? final.score_home + final.score_away >= 3 :
      final.score_home > 0 && final.score_away > 0);
    for (const method of methods) {
      const p = probabilities[method];
      totals[method].correct += Number(Number(p >= 0.5) === actual);
      totals[method].brier += (p - actual) ** 2;
      totals[method].log_loss -= Math.log(actual ? p : 1 - p);
    }
    return [{...row, status: 'scored', [goals ? 'actual_over' : 'actual_btts']: Boolean(actual),
      score: [final.score_home, final.score_away], evidence: final.source_receipts}];
  });
  const scored = rows.filter(row => row.status === 'scored').length;
  return {workflow_run: capture.workflow_run, scored, rows,
    metrics: scored ? Object.fromEntries(methods.map(method => {
      const {correct, brier, log_loss} = totals[method];
      return [method, {correct, brier: brier / scored, log_loss: log_loss / scored}];
    })) : null, paper_roi: 'UNMEASURABLE_NO_EXECUTABLE_PRICE_RECEIPTS'};
}

if (require.main === module) {
  const json = name => JSON.parse(fs.readFileSync(path.join(__dirname, '..', name), 'utf8'));
  const now = Date.now();
  const finals = [...audit.normalizeFootballHistory(json('research-history.json'), now),
    ...audit.normalizeFootballResults(json('football-expanded-data.json'), now)];
  const args = process.argv.slice(2);
  const goals = args[0] === '--totals';
  if (goals) args.shift();
  const capture = json(goals ? 'research/totals-first-capture.json' : 'research/btts-first-capture.json');
  for (const file of args) {
    const report = JSON.parse(fs.readFileSync(file, 'utf8'));
    capture.fixtures.push(...report.fixtures);
  }
  console.log(JSON.stringify(score(capture, finals, now), null, 2));
}
module.exports = {score};
