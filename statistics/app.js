'use strict';

const engine = ResearchEngine;
const sportNames = {all:'All sports',football:'Football',racing:'Horse racing',tennis:'Tennis',nfl:'NFL',darts:'Darts',rugby:'Rugby'};
const feeds = {
  'research-dashboard-data.json':'football', 'football-expanded-data.json':'football',
  'international-football-data.json':'football', 'historical-reliability-data.json':'extra',
  'racing-research-data.json':'racing', 'racing-future-data.json':'racing-future',
  'horse-context-data.json':'racing-context', 'other-sports-data.json':'other',
  'rugby-research-data.json':'rugby', 'rugby/pro-d2-results.json':'rugby-results',
  'darts/feed.json':'extra', 'darts/analysis.json':'extra'
};
const $ = id => document.getElementById(id);
const dateText = new Intl.DateTimeFormat('en-GB',{dateStyle:'medium',timeStyle:'short',timeZone:'Europe/London'});
const pct = value => new Intl.NumberFormat('en-GB',{style:'percent',maximumFractionDigits:1}).format(value);
const filterKey = 'value-watch-statistics-filters-v1';
const probability = value => Number.isFinite(value) && value >= 0 && value <= 1;
const formatTime = value => Number.isFinite(Date.parse(value)) ? dateText.format(new Date(value)) + ' UK' : 'Time unavailable';
let events = [], documents = {}, changes = new Map();

function add(parent, tag, text, className) {
  const element = document.createElement(tag);
  if (text !== undefined) element.textContent = text;
  if (className) element.className = className;
  parent.append(element);
  return element;
}

function dateRange() {
  const today = engine.day(new Date().toISOString());
  const offset = Number($('range').value);
  const shift = days => new Date(Date.parse(today + 'T12:00Z') + days * 86400000).toISOString().slice(0,10);
  $('from').value = offset === 1 ? shift(1) : today;
  $('to').value = shift(offset);
}

function dartsEvents(now) {
  const feed = documents['darts/feed.json'];
  const analysis = documents['darts/analysis.json'];
  const modelReady = analysis?.model === 'DARTS_ELO_K24_RESEARCH_V1' && analysis.odds === null &&
    analysis.expected_value === null && analysis.betting_eligible === 0;
  const forecasts = new Map((modelReady ? analysis.fixtures : []).map(row => [row.id,row]));
  return (feed?.fixtures || []).filter(row => row.start_utc && row.player_a?.name && row.player_b?.name).map(row => {
    const forecast = forecasts.get(row.id);
    const valid = forecast?.start_utc === row.start_utc &&
      forecast.player_a?.id === row.player_a.id && forecast.player_b?.id === row.player_b.id &&
      Date.parse(analysis.generated_at_utc) < Date.parse(row.start_utc) &&
      now - Date.parse(analysis.generated_at_utc) <= 86400000 &&
      probability(forecast.prob_a) && probability(forecast.prob_b) &&
      Math.abs(forecast.prob_a + forecast.prob_b - 1) < .002;
    return {id:'darts:' + row.id,sport:'darts',name:row.player_a.name + ' vs ' + row.player_b.name,competition:row.competition,
      startUTC:row.start_utc,observedAt:feed.generated_at_utc,providerStatus:row.status,
      ttlMs:86400000,choices:[row.player_a,row.player_b].map((player,index) => ({
        id:player.id,label:player.name,market:'Match winner',probability:valid ? [forecast.prob_a,forecast.prob_b][index] : null
      })),model:valid ? {name:analysis.model,observedAt:analysis.generated_at_utc} : null};
  });
}

function estimate(event, now) {
  if (!engine.statusOf(event,now).selectable || event.provisionalEntry) return null;
  const season = event.sport === 'football' && (event.apiSeasonComparison || event.seasonComparison);
  const stamp = season ? season.observed_at_utc || event.observedAt : event.model?.observedAt || event.observedAt;
  const choices = event.choices.map(choice => ({...choice,probability:season
    ? season[{home:'prob_home',draw:'prob_draw',away:'prob_away'}[choice.id]] : choice.probability}));
  if ((!season && !event.model) || choices.length < 2 || !choices.every(choice => probability(choice.probability))) return null;
  choices.sort((a,b) => b.probability - a.probability);
  return {event,choices,leader:choices[0],stamp,model:season ? season.method : event.model.name};
}

function recordChanges(rows) {
  const key = 'value-watch-statistics-estimates-v1';
  let previous = {};
  try { previous = JSON.parse(localStorage.getItem(key)) || {}; } catch {}
  const next = {};
  changes = new Map();
  for (const {event,choices,stamp,model} of rows) {
    for (const choice of choices) {
      const id = JSON.stringify([event.id,choice.id,choice.market,model]);
      const old = previous[id];
      const changed = probability(old?.value) && Date.parse(old.stamp) < Date.parse(stamp) &&
        Math.abs(choice.probability - old.value) >= .0005;
      const prior = changed ? old.value : old?.stamp === stamp && probability(old.prior) ? old.prior : null;
      next[id] = {value:choice.probability,stamp,prior};
      if (prior !== null) changes.set(id,prior);
    }
  }
  try { localStorage.setItem(key,JSON.stringify(next)); } catch {}
}

function renderHistory(panel, event, choice) {
  add(panel,'h3',choice.label + ' · Recent results');
  const history = add(panel,'ol');
  if (event.sport === 'racing') {
    const runs = event.stats?.recent?.find(row => row.participantId === choice.id)?.runs || [];
    for (const run of [...runs].sort((a,b) => b.date.localeCompare(a.date)).slice(0,5)) {
      const finish = run.position === null ? (run.finishStatus || 'Position unavailable') :
        'Position ' + run.position + (run.runnerCount ? ' of ' + run.runnerCount : '');
      add(history,'li',[run.date,finish,run.course,run.distance,run.going].filter(Boolean).join(' · '));
    }
  } else if (event.sport === 'football' || event.sport === 'rugby') {
    const football = event.sport === 'football';
    const source = documents[football ? 'historical-reliability-data.json' : 'rugby/pro-d2-results.json'];
    const team = choice.label.trim().toLowerCase();
    const matches = (source?.results || []).flatMap(match => {
      const date = match.kickoff_utc || match.date;
      const home = match.home?.trim().toLowerCase() === team;
      const away = match.away?.trim().toLowerCase() === team;
      const h = football ? match.score_home : match.home_points, a = football ? match.score_away : match.away_points;
      if (!(home || away) || !(Date.parse(date) < Date.now()) || !Number.isInteger(h) || !Number.isInteger(a)) return [];
      const diff = home ? h-a : a-h;
      return [{date,venue:home ? 'Home' : 'Away',outcome:diff > 0 ? 'Win' : diff < 0 ? 'Loss' : 'Draw',
        label:match.home + ' ' + h + '–' + a + ' ' + match.away}];
    }).sort((a,b) => b.date.localeCompare(a.date));
    const filter = add(panel,'label','Venue ');
    const select = add(filter,'select');
    for (const venue of ['All matches','Home','Away']) add(select,'option',venue);
    const summary = add(panel,'p');
    panel.append(history);
    const draw = () => {
      const rows = matches.filter(row => select.selectedIndex === 0 || row.venue === select.value).slice(0,5);
      history.replaceChildren();
      summary.textContent = rows.length ? ['Win','Draw','Loss'].map(outcome =>
        rows.filter(row => row.outcome === outcome).length + ' ' + outcome.toLowerCase()).join(' · ') :
        'No matching results in the published history.';
      for (const row of rows) add(history,'li',[row.date.slice(0,10),row.outcome,row.label,row.venue].join(' · '));
    };
    select.addEventListener('change',draw);
    draw();
    add(panel,'small',football ? 'Source-reported results · seven-competition archive.' : 'Published Pro D2 results.');
    return;
  } else if (event.sport === 'nfl' || event.sport === 'tennis') {
    const count = event.model?.trainingMatches;
    if (Number.isInteger(count)) add(panel,'p','Model training sample · ' + count + ' matches');
  } else if (event.sport === 'darts') {
    const results = (documents['darts/feed.json']?.results || []).filter(row =>
      Date.parse(row.played_at) < Date.now() && [row.player_a?.id,row.player_b?.id].includes(choice.id));
    for (const row of [...results].sort((a,b) => b.played_at.localeCompare(a.played_at)).slice(0,5)) {
      const opponent = row.player_a.id === choice.id ? row.player_b : row.player_a;
      add(history,'li',row.played_at.slice(0,10) + ' · ' + (row.winner_id === choice.id ? 'Win' : 'Loss') + ' vs ' + opponent.name);
    }
  }
  if (!history.childElementCount) add(panel,'p','Recent results unavailable in the published feed.');
}

function render() {
  const root = $('charts');
  root.replaceChildren();
  const from = $('from').value, to = $('to').value, now = Date.now();
  if (!from || !to || from > to) {
    add(root,'p','Choose a valid date range.');
    return;
  }
  const selected = $('sport').value, competition = $('competition').value;
  try { localStorage.setItem(filterKey,JSON.stringify({sport:selected,range:$('range').value,from,to})); } catch {}
  for (const [sport,label] of Object.entries(sportNames)) {
    if (sport === 'all' || (selected !== 'all' && sport !== selected)) continue;
    const upcoming = events.filter(event => event.sport === sport && (!competition || event.competition === competition) && Date.parse(event.startUTC) > now &&
      engine.day(event.startUTC) >= from && engine.day(event.startUTC) <= to &&
      !/CANCEL|ABANDON|VOID|FINAL|FINISH|WEIGHEDIN/i.test(event.providerStatus || ''));
    const rows = upcoming.map(event => estimate(event,now)).filter(Boolean)
      .sort((a,b) => b.leader.probability - a.leader.probability || Date.parse(a.event.startUTC) - Date.parse(b.event.startUTC));
    const section = add(root,'section');
    add(section,'h2',label);
    add(section,'p',upcoming.length + ' upcoming · ' + rows.length + ' with usable estimates');
    if (!rows.length) add(section,'p',upcoming.length ? 'Estimates unavailable for these fixtures.' : 'No upcoming fixtures in these dates.');
    for (const row of rows.slice(0,selected === 'all' ? 5 : rows.length)) {
      const {event,leader,choices,stamp,model} = row;
      const fixture = add(section,'article',undefined,'fixture');
      const detail = add(fixture,'details');
      const previous = changes.get(JSON.stringify([event.id,leader.id,leader.market,model]));
      const movement = previous === undefined ? '' : ' · ' + ((leader.probability-previous)*100).toFixed(1) + ' pp';
      add(detail,'summary',leader.label + ' · ' + pct(leader.probability) + movement + ' · ' + event.name + ' · ' + formatTime(event.startUTC));
      const bar = add(fixture,'div',undefined,'meter-row');
      // Keep a visual scale visible on the chart even when details are collapsed.
      fixture.prepend(bar);
      const meter = add(bar,'meter');
      meter.max = 1;
      meter.value = leader.probability;
      meter.setAttribute('aria-label',leader.label + ' model estimate');
      add(bar,'span',pct(leader.probability));
      const basis = event.model?.probabilityKind === 'EXPERIMENTAL_CONTEXT_WEIGHT' ? 'Research ranking weight' : leader.market;
      add(detail,'p',basis + ' · ' + (model || 'Current-season comparison') + ' · ' + formatTime(stamp));
      add(detail,'p',choices.map(choice => choice.label + ' ' + pct(choice.probability)).join(' · '));
      add(detail,'h3','What changed?');
      add(detail,'p',previous === undefined ? 'No previous comparable estimate captured on this device.' :
        pct(previous) + ' → ' + pct(leader.probability) + ' · Reason unavailable.');
      for (const choice of choices.filter(choice => !['draw','tie'].includes(choice.id))) {
        const form = add(detail,'details',undefined,'form');
        add(form,'summary',choice.label + ' · Show history');
        form.addEventListener('toggle', () => {
          if (form.open && form.childElementCount === 1) renderHistory(form,event,choice);
        });
      }
    }
  }
}

async function refresh() {
  $('refresh').disabled = true;
  $('status').textContent = 'Checking published snapshots…';
  try {
    const loads = await Promise.allSettled(Object.entries(feeds).map(async ([path,kind]) => {
      const response = await fetch('../' + path,{cache:'no-store',signal:AbortSignal.timeout(15000)});
      if (!response.ok) throw Error(path);
      const document = await response.json();
      if (!PaperLab.safe(document) || Date.parse(document.generated_at_utc) > Date.now()) throw Error(path);
      return {path,kind,document};
    }));
    const loaded = loads.filter(result => result.status === 'fulfilled').map(result => result.value);
    documents = Object.fromEntries(loaded.map(item => [item.path,item.document]));
    const now = Date.now();
    events = [...engine.normalizeFeeds(loaded,now),...dartsEvents(now)];
    updateCompetitions();
    recordChanges(events.map(event => estimate(event,now)).filter(Boolean));
    $('status').textContent = 'Checked ' + formatTime(now) +
      (loaded.length < loads.length ? ' · ' + (loads.length-loaded.length) + ' snapshots unavailable' : '') +
      ' · Paper research only';
    render();
  } finally {
    $('refresh').disabled = false;
  }
}

function updateCompetitions() {
  const menu = $('competition'), previous = menu.value;
  const sport = $('sport').value;
  const values = [...new Set(events.filter(event => sport === 'all' || event.sport === sport)
    .map(event => event.competition).filter(Boolean))].sort();
  menu.replaceChildren();
  add(menu,'option','All competitions').value = '';
  for (const value of values) add(menu,'option',value).value = value;
  menu.value = values.includes(previous) ? previous : '';
}

for (const [value,label] of Object.entries(sportNames)) add($('sport'),'option',label).value = value;
dateRange();
try {
  const filter = JSON.parse(localStorage.getItem(filterKey));
  if (filter && Object.hasOwn(sportNames,filter.sport)) $('sport').value = filter.sport;
  if (['0','1','6','custom'].includes(filter?.range)) {
    $('range').value = filter.range;
    if (filter.range === 'custom') {
      $('from').value = filter.from;
      $('to').value = filter.to;
    } else dateRange();
  }
} catch {}
$('sport').addEventListener('change',() => { updateCompetitions(); render(); });
$('competition').addEventListener('change',render);
$('range').addEventListener('change',() => {
  if ($('range').value !== 'custom') dateRange();
  render();
});
for (const id of ['from','to']) $(id).addEventListener('change',() => { $('range').value = 'custom'; render(); });
$('refresh').addEventListener('click',refresh);
refresh();
