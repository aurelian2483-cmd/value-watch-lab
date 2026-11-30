'use strict';
const assert = require('node:assert/strict');
const {build} = require('../scripts/build_nuke_settlement.cjs');
const start = '2026-11-30T20:00:00Z';
const match = {
  sport:'football',event_id:JSON.stringify(['football',JSON.stringify(['PL','Home','Away']),start]),
  fixture:'Home vs Away',market:'FOOTBALL_90_MINUTE_1X2',start_utc:start,pick:'home',methods:[],
  outcomes:['home','draw','away'].map(id=>({id}))
};
const observed = at=>({basis:'SOURCE_OBSERVED',source:'https://example.com/',bookmaker:'Sample',
  prices:{home:2,draw:3,away:4},source_sha256:'a'.repeat(64),observed_at_utc:at});
const race = {sport:'racing',event_id:'r1',start_utc:start,market:'WIN',pick:null,field_fresh:true,forecast_fresh:false};
const archive = [
  {captured:Date.parse('2026-11-30T18:00:00Z'),sha256:'first',decisions:[{...match,price:observed('2026-11-30T17:59:00Z')}]},
  {captured:Date.parse('2026-11-30T19:45:00Z'),sha256:'second',decisions:[race,{...match,pick:'away',price:observed('2026-11-30T19:44:00Z')}]}
];
const final = {league:'PL',home:'Home',away:'Away',startUTC:start,score_home:1,score_away:0,source_receipts:[]};
const now = Date.parse('2026-11-30T22:00:00Z');
const report = build(archive,[final],[],now);
assert.equal(report.coverage.unique_picks,1);
assert.equal(report.coverage.settled,1);
assert.equal(report.first_20_elapsed[0].pick,'home');
assert.equal(report.first_20_elapsed[0].hit,true);
assert.equal(report.first_20_elapsed[0].latest_pre_start_price.receipt_sha256,'second');
assert.deepEqual(report.premier_league_price_pilot,{picks:1,elapsed:1,decision_time:1,late_pre_kickoff:1,both:1});
assert.equal(report.racing_near_off.races_with_fresh_field,1);
assert.equal(report.racing_near_off.races_with_fresh_forecast,0);
assert.equal(build(archive,[final,{...final,score_away:1}],[],now).coverage.disputed,1);
assert.equal(build(archive,[{...final,startUTC:'2026-11-30T20:15:00Z'}],[],now).coverage.pending,1);
assert.equal(build(archive,[final],[],Date.parse('2026-11-30T19:50:00Z')).coverage.with_late_price,0);
console.log('PASS frozen first pick, exact kickoff, conflict, price timing and near-off field coverage');
const nflPick = {...match,sport:'nfl',event_id:'2026_12_AWAY_HOME',market:'GAME_RESULT_INCLUDING_OVERTIME',
  pick:'draw',outcomes:[{id:'home',label:'HOME'},{id:'draw',label:'Tie'},{id:'away',label:'AWAY'}]};
const nflArchive = [{captured:archive[0].captured,sha256:'nfl-first',decisions:[nflPick]}];
const corroboration = {event_id:nflPick.event_id,start_utc:start,market:nflPick.market,home:'HOME',away:'AWAY',
  nflverse_score:[21,21],espn_score:[21,21]};
assert.equal(build(nflArchive,[],[],now,[corroboration]).rows[0].hit,true);
assert.equal(build(nflArchive,[],[],now,[{...corroboration,espn_score:[21,24]}]).coverage.disputed,1);
assert.equal(build(nflArchive,[],[],now,[{...corroboration,away:'OTHER'}]).coverage.pending,1);
console.log('PASS corroborated NFL tie, conflicting final and wrong opponent safeguards');
const racePick = {...race,pick:'horse-1',outcomes:[{id:'horse-1'},{id:'horse-2'}],
  methods:[{name:'Context form',forecast_hash:'context'}]};
const raceArchive = [{captured:archive[0].captured,sha256:'race-first',decisions:[racePick]}];
const changedField = {event_id:racePick.event_id,start_utc:start,forecast_hash:'context',
  frozen_field:['horse-1','horse-2'],final_starters:['horse-1'],withdrawals:[{id:'horse-2'}],
  field_changed:true,observed_finish:3,source:{observed_at_utc:'2026-11-30T21:00:00Z'}};
const voided = build(raceArchive,[],[],now,[],[changedField]);
assert.equal(voided.coverage.void,1);
assert.equal(voided.rows[0].field_observation.top_three_hit,true);
assert.equal(voided.rows[0].hit,undefined);
assert.equal(build(raceArchive,[],[],now,[],[{...changedField,forecast_hash:'different'}]).coverage.pending,1);
console.log('PASS final field change voids original paper pick and preserves observed finish');
