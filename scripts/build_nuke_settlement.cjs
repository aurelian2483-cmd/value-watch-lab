'use strict';
const fs = require('node:fs');
const path = require('node:path');
const {gunzipSync} = require('node:zlib');
const {createHash} = require('node:crypto');
const A = require('../research-audit-core.js');

const root = path.resolve(__dirname,'..');
const json = file => JSON.parse(fs.readFileSync(file,'utf8'));
const sha = record => createHash('sha256').update(JSON.stringify(record)).digest('hex');
const identity = row => JSON.stringify([row.sport,row.event_id,Date.parse(row.start_utc),row.market]);
const normalize = value => value.trim().toLowerCase();
const footballKey = (league,home,away,start) => JSON.stringify([league,normalize(home),normalize(away),Date.parse(start)]);

function archive(directory, now) {
  const records = [];
  for (const file of fs.readdirSync(directory,{recursive:true}).filter(name=>name.endsWith('.json.gz'))) {
    const {sha256,...record} = JSON.parse(gunzipSync(fs.readFileSync(path.join(directory,file))));
    const captured = Date.parse(record.captured_at_utc);
    if (sha(record)!==sha256 || path.basename(file)!==sha256+'.json.gz' ||
        record.policy!=='NUKE_PAPER_V1' || record.research_only!==true || record.publication_gate!=='BLOCKED' ||
        !(captured<=now)) throw Error('Invalid NUKE archive: '+file);
    records.push({captured,sha256,decisions:record.decisions});
  }
  return records.sort((a,b)=>a.captured-b.captured || a.sha256.localeCompare(b.sha256));
}

function resultIndex(data, key) {
  const results = new Map();
  for (const row of data) {
    const id = key(row);
    if (!results.has(id)) results.set(id,[]);
    results.get(id).push(row);
  }
  return results;
}

function matchingPrice(row, observation, captured) {
  const price = observation.price;
  const field = entry => entry.outcomes.map(o=>o.id).sort().join('|');
  const seen = Date.parse(price?.observed_at_utc);
  return price?.basis==='SOURCE_OBSERVED' && price.bookmaker && price.source &&
    price.prices && seen<=captured && captured-seen<=1800000 && seen<Date.parse(row.start_utc) &&
    field(row)===field(observation) && Number.isFinite(price.prices[row.pick]) && price.prices[row.pick]>1;
}

function build(records, football, horses, now, nfl = [], fields = []) {
  const first = new Map(), observations = new Map(), racing = new Map();
  const racingReasons = {};
  const footballResults = resultIndex(football,row=>footballKey(row.league,row.home,row.away,row.startUTC));
  const horseResults = resultIndex(horses,row=>row.record_sha256);
  const fieldResults = resultIndex(fields,row=>JSON.stringify([row.event_id,Date.parse(row.start_utc),row.forecast_hash]));
  const nflResults = resultIndex(nfl,row=>JSON.stringify([row.event_id,Date.parse(row.start_utc)]));
  for (const receipt of records) for (const row of receipt.decisions) {
    const id = identity(row), start = Date.parse(row.start_utc);
    if (!(start>receipt.captured+300000)) continue;
    if (row.pick!==null && !first.has(id)) first.set(id,{row,receipt});
    if (row.price) {
      if (!observations.has(id)) observations.set(id,[]);
      observations.get(id).push({row,captured:receipt.captured,receipt:receipt.sha256});
    }
    if (row.sport==='racing' && typeof row.field_fresh==='boolean' && start-receipt.captured<=1800000) {
      const stat = racing.get(id) || {observations:0,fresh_field_observations:0,fresh_forecast_observations:0};
      stat.observations++;
      if (row.forecast_reason) racingReasons[row.forecast_reason]=(racingReasons[row.forecast_reason]||0)+1;
      stat.fresh_field_observations+=Number(row.field_fresh);
      stat.fresh_forecast_observations+=Number(row.forecast_fresh===true);
      racing.set(id,stat);
    }
  }

  const rows = [];
  for (const [id,{row,receipt}] of first) {
    const start = Date.parse(row.start_utc);
    let result = {state:'pending',reason:start>now?'EVENT_NOT_STARTED':'NO_CORROBORATED_FINAL'};
    if (start<now && row.sport==='football' && row.market==='FOOTBALL_90_MINUTE_1X2') {
      const [sport,key,scheduled] = JSON.parse(row.event_id);
      const [league,home,away] = JSON.parse(key);
      if (sport==='football' && Date.parse(scheduled)===start) {
        const finals = footballResults.get(footballKey(league,home,away,row.start_utc)) || [];
        const outcomes = new Set(finals.map(r=>JSON.stringify([r.score_home,r.score_away])));
        if (outcomes.size>1) result={state:'disputed',reason:'CORROBORATED_SCORE_CONFLICT'};
        if (outcomes.size===1) {
          const final=finals[0];
          result={state:'settled',actual:final.score_home===final.score_away?'draw':final.score_home>final.score_away?'home':'away',
            evidence:{score:[final.score_home,final.score_away],sources:final.source_receipts,source_record_sha256:final.record_sha256}};
        }
      }
    } else if (start<now && row.sport==='racing' && row.market==='WIN') {
      const digest = row.methods.find(method=>method.name==='Context form')?.forecast_hash;
      const snapshots = (fieldResults.get(JSON.stringify([row.event_id,start,digest])) || [])
        .filter(field=>JSON.stringify([...field.frozen_field].sort())===
          JSON.stringify(row.outcomes.map(outcome=>outcome.id).sort()));
      const field = snapshots.sort((a,b)=>Date.parse(b.source.observed_at_utc)-Date.parse(a.source.observed_at_utc))[0];
      const finals = (horseResults.get(digest)||[]).filter(r=>Date.parse(r.startUTC)===start &&
        r.cross_source_evidence?.verification==='TWO_PUBLISHER_RESULT_CORROBORATED' &&
        r.cross_source_evidence.record_sha256===digest &&
        String(r.cross_source_evidence.winner_horse_id)===String(r.winner_horse_id) &&
        row.outcomes.some(o=>o.id===String(r.winner_horse_id)));
      const winners = new Set(finals.map(r=>String(r.winner_horse_id)));
      if (winners.size>1) result={state:'disputed',reason:'CORROBORATED_WINNER_CONFLICT'};
      if (winners.size===1) result={state:'settled',actual:[...winners][0],evidence:finals[0].cross_source_evidence};
      if (field) {
        const finish = Number.isInteger(field.observed_finish) && field.observed_finish>0 ? field.observed_finish : null;
        result.field_observation={...field,observed_finish:finish,
          win_hit:finish===null?null:finish===1,top_three_hit:finish===null?null:finish<=3};
        if (field.field_changed) result={...result,state:'void',reason:'FROZEN_FIELD_CHANGED',
          evidence:result.field_observation};
      }
    } else if (start<now && row.sport==='nfl' && row.market==='GAME_RESULT_INCLUDING_OVERTIME') {
      const matching = (nflResults.get(JSON.stringify([row.event_id,start])) || []).filter(observation=>
        observation.market===row.market && ['home','away'].every(side=>
          row.outcomes.find(outcome=>outcome.id===side)?.label===observation[side]));
      const scores = new Set(matching.flatMap(o=>[JSON.stringify(o.nflverse_score),JSON.stringify(o.espn_score)]));
      if (scores.size>1) result={state:'disputed',reason:'NFL_RESULT_SOURCE_CONFLICT'};
      if (scores.size===1) {
        const [home,away]=matching[0].nflverse_score;
        result={state:'settled',actual:home===away?'draw':home>away?'home':'away',evidence:matching[0]};
      }
    } else if (start<now) {
      result={state:'pending',reason:'NO_CORROBORATED_RESULT_ADAPTER'};
    }
    if (result.state==='settled') result.hit=result.actual===row.pick;
    const decisionPrice = matchingPrice(row,row,receipt.captured) ? row.price : null;
    const late = (observations.get(id)||[]).filter(item=>item.captured>=receipt.captured &&
      (!decisionPrice || (item.row.price.bookmaker===decisionPrice.bookmaker && item.row.price.source===decisionPrice.source)) &&
      start-Date.parse(item.row.price.observed_at_utc)<=1800000 && matchingPrice(row,item.row,item.captured))
      .sort((a,b)=>Date.parse(b.row.price.observed_at_utc)-Date.parse(a.row.price.observed_at_utc))[0];
    rows.push({sport:row.sport,fixture:row.fixture,event_id:row.event_id,market:row.market,
      start_utc:row.start_utc,pick:row.pick,receipt_sha256:receipt.sha256,
      decision_price:decisionPrice,latest_pre_start_price:late && start<=now ?
        {price:late.row.price,receipt_sha256:late.receipt} : null,...result});
  }
  rows.sort((a,b)=>Date.parse(a.start_utc)-Date.parse(b.start_utc));
  const samples = [...racing.values()];
  const elapsed = rows.filter(row=>Date.parse(row.start_utc)<now);
  const first20 = elapsed.slice(0,20);
  const premier = rows.filter(row=>row.sport==='football' && JSON.parse(JSON.parse(row.event_id)[1])[0]==='PL');
  const attested = price => /^[a-f0-9]{64}$/i.test(price?.source_sha256 || '');
  return {schema_version:1,policy:'NUKE_PAPER_V1',generated_at_utc:new Date(now).toISOString(),
    research_only:true,publication_gate:'BLOCKED',roi:null,closing_line_value:null,
    coverage:{receipts:records.length,unique_picks:rows.length,elapsed:elapsed.length,
      settled:rows.filter(row=>row.state==='settled').length,pending:rows.filter(row=>row.state==='pending').length,
      disputed:rows.filter(row=>row.state==='disputed').length,void:rows.filter(row=>row.state==='void').length,
      with_decision_price:rows.filter(row=>row.decision_price).length,with_late_price:rows.filter(row=>row.latest_pre_start_price).length,
      with_both_prices:rows.filter(row=>row.decision_price && row.latest_pre_start_price).length},
    premier_league_price_pilot:{picks:premier.length,elapsed:premier.filter(row=>Date.parse(row.start_utc)<now).length,
      decision_time:premier.filter(row=>attested(row.decision_price)).length,
      late_pre_kickoff:premier.filter(row=>attested(row.latest_pre_start_price?.price)).length,
      both:premier.filter(row=>attested(row.decision_price) && attested(row.latest_pre_start_price?.price)).length},
    first_20_elapsed:first20,racing_near_off:{window_minutes:'5–30',sampled_races:samples.length,forecast_rejection_observations:racingReasons,
      races_with_fresh_field:samples.filter(s=>s.fresh_field_observations>0).length,
      races_with_fresh_forecast:samples.filter(s=>s.fresh_forecast_observations>0).length,
      observations:samples.reduce((a,s)=>a+s.observations,0)},
    notes:['First captured pick per exact event, start and market. No historical backfill.',
      'Settled refers to an exact join to a corroborated result already present in the research archives.',
      'A weighed-in primary racecard with a changed field voids the frozen racing trial pick. Finishing position remains an observation. Darts awaits a corroborated adapter.',
      'Prices are source observations. Late prices are the latest eligible archived sample, not certified closing odds. Place terms are unavailable.',
      'Near-off freshness is a count among sampled races. It does not measure unsampled pre-off minutes.'], rows};
}

if (require.main===module) {
  const now=Date.now();
  const football=[...A.normalizeFootballHistory(json(path.join(root,'research-history.json')),now),
    ...A.normalizeFootballResults(json(path.join(root,'football-expanded-data.json')),now)];
  const horses=json(path.join(root,'horse-context-data.json')).performance?.cross_source_entries||[];
  const evidenceDirectory=path.join(root,'research/nuke-result-evidence');
  const retainedNFL=fs.existsSync(evidenceDirectory) ? fs.readdirSync(evidenceDirectory).flatMap(name=>{
    const entry=json(path.join(evidenceDirectory,name));
    if (sha(entry)!==name.replace(/\.json$/,'')) throw Error('Result evidence archive integrity failure');
    return entry.market==='GAME_RESULT_INCLUDING_OVERTIME' ? [entry.result] : [];
  }) : [];
  const nfl=process.argv[2] ? json(process.argv[2]) : [];
  const records=archive(path.join(root,'research/nuke-decision-archive'),now);
  const fields=process.argv[3] ? json(process.argv[3]) : [];
  const retainedFields=fs.existsSync(evidenceDirectory) ? fs.readdirSync(evidenceDirectory).flatMap(name=>{
    const entry=json(path.join(evidenceDirectory,name));
    return entry.market==='WIN' && entry.result?.frozen_field ? [entry.result] : [];
  }) : [];
  const report=build(records,football,horses,now,[...nfl,...retainedNFL],[...fields,...retainedFields]);
  report.last_capture_at_utc=records.length?new Date(records.at(-1).captured).toISOString():null;
  const priceCandidates=new Set();
  const pilot=records.map(receipt=>({...receipt,decisions:receipt.decisions.filter(row=>
    row.sport==='football' && JSON.parse(JSON.parse(row.event_id)[1])[0]==='PL').map(row=>{
      const lead=Date.parse(row.start_utc)-receipt.captured;
      if (row.pick!==null && lead>300000 && lead<=7200000) priceCandidates.add(identity(row));
      const eligible=row.pick!==null && lead<=7200000 && /^[a-f0-9]{64}$/i.test(row.price?.source_sha256 || '') &&
        matchingPrice(row,row,receipt.captured);
      return eligible ? row : {...row,pick:null};
    })}));
  const priced=build(pilot,football,[],now);
  report.priced_premier_league_trial={decision_window_minutes:'5–120',candidates:priceCandidates.size,
    without_usable_price:[...priceCandidates].filter(id=>!priced.rows.some(row=>identity(row)===id)).length,coverage:priced.coverage,rows:priced.rows,
    note:'Separate first priced paper decision. Original NUKE receipts are preserved.'};
  const evidencePath=path.join(root,'research/nuke-result-evidence');
  fs.mkdirSync(evidencePath,{recursive:true});
  for (const row of report.rows.filter(row=>row.state==='settled' || row.state==='void')) {
    const evidence={event_id:row.event_id,market:row.market,start_utc:row.start_utc,actual:row.actual ?? null,result:row.evidence};
    const digest=sha(evidence), file=path.join(evidencePath,digest+'.json');
    if (fs.existsSync(file)) {
      if (sha(json(file))!==digest) throw Error('Result evidence archive integrity failure');
    } else fs.writeFileSync(file,JSON.stringify(evidence,null,2)+'\n',{flag:'wx'});
    row.result_evidence_sha256=digest;
  }
  fs.writeFileSync(path.join(root,'research/nuke-settlement-report.json'),JSON.stringify(report,null,2)+'\n');
  console.log(JSON.stringify({coverage:report.coverage,racing_near_off:report.racing_near_off}));
}
module.exports={archive,build};
