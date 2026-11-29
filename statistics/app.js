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
const kickoffText = new Intl.DateTimeFormat('en-GB',{weekday:'short',day:'numeric',month:'short',hour:'2-digit',minute:'2-digit',timeZone:'Europe/London'});
const pct = value => new Intl.NumberFormat('en-GB',{style:'percent',maximumFractionDigits:1}).format(value);
const filterKey = 'value-watch-statistics-filters-v1';
const probability = value => Number.isFinite(value) && value >= 0 && value <= 1;
const formatTime = value => Number.isFinite(new Date(value).getTime()) ? dateText.format(new Date(value)) + ' UK' : 'Time unavailable';
const watchKey = 'value-watch-statistics-watch-v1';
const quoteKey = 'value-watch-statistics-quotes-v1';
let events = [], documents = {}, changes = new Map(), quotes = new Map();
let sportSelection = 'all', rangeSelection = '6';
const watched = new Set(readStorage(watchKey, []).filter(value => typeof value === 'string'));

function readStorage(key, fallback) {
  try {
    const value = JSON.parse(localStorage.getItem(key));
    if (value && Array.isArray(value) === Array.isArray(fallback) && typeof value === 'object') return value;
  } catch {}
  return fallback;
}

function add(parent, tag, text, className) {
  const element = document.createElement(tag);
  if (text !== undefined) element.textContent = text;
  if (className) element.className = className;
  parent.append(element);
  return element;
}

function dateRange() {
  const today = engine.day(new Date().toISOString());
  const offset = Number(rangeSelection);
  const shift = days => new Date(Date.parse(today + 'T12:00Z') + days * 86400000).toISOString().slice(0,10);
  $('from').value = offset === 1 ? shift(1) : today;
  $('to').value = shift(offset);
}

function dartsEvents(now) {
  const feed = documents['darts/feed.json'];
  const analysis = documents['darts/analysis.json'];
  const modelReady = analysis?.model === 'DARTS_ELO_K24_RESEARCH_V1' && analysis.odds === null &&
    analysis.expected_value === null && analysis.betting_eligible === false;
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

const historyAliases = new Map(Object.entries({
  bayerleverkusen:'bayer04leverkusen', leverkusen:'bayer04leverkusen',
  mainz:'1fsvmainz05', mainz05:'1fsvmainz05', leipzig:'rbleipzig',
  hoffenheim:'tsghoffenheim', espanyol:'rcdespanyoldebarcelona'
}));

function footballHistoryKey(name) {
  const key = ValueWatchReliability.teamKey(name);
  return historyAliases.get(key) || key;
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
    const teamKey = football ? footballHistoryKey : name => name?.trim().toLowerCase();
    const team = teamKey(choice.label);
    const matches = (source?.results || []).flatMap(match => {
      const date = match.kickoff_utc || match.date;
      const home = teamKey(match.home) === team;
      const away = teamKey(match.away) === team;
      const h = football ? match.score_home : match.home_points, a = football ? match.score_away : match.away_points;
      if (!team || home === away || !(Date.parse(date) < Date.now()) || !Number.isInteger(h) || !Number.isInteger(a)) return [];
      const diff = home ? h-a : a-h;
      return [{date,venue:home ? 'Home' : 'Away',outcome:diff > 0 ? 'Win' : diff < 0 ? 'Loss' : 'Draw',
        label:match.home + ' ' + h + '–' + a + ' ' + match.away}];
    }).sort((a,b) => b.date.localeCompare(a.date));
    const filter = add(panel,'label','Venue ');
    const select = add(filter,'select');
    for (const venue of ['All matches','Home','Away']) add(select,'option',venue);
    const counts = add(panel,'div',undefined,'form-counts');
    const sample = add(counts,'span');
    const summary = add(counts,'span');
    history.classList.add('result-list');
    panel.append(history);
    const draw = () => {
      const rows = matches.filter(row => select.selectedIndex === 0 || row.venue === select.value).slice(0,5);
      history.replaceChildren();
      sample.textContent = rows.length ? 'Last ' + rows.length + (rows.length === 1 ? ' match' : ' matches') : 'No published results for this filter.';
      summary.textContent = rows.length ? ['Win','Draw','Loss'].map((outcome,index) => {
        const count = rows.filter(row => row.outcome === outcome).length;
        return count + ' ' + (count === 1 ? outcome.toLowerCase() : ['wins','draws','losses'][index]);
      }).join(' · ') : '';
      for (const row of rows) {
        const item = add(history,'li');
        add(item,'abbr',row.outcome[0]).title = row.outcome;
        add(item,'span',row.label);
        add(item,'small',row.venue);
      }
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

// The public desk publishes only quotes which passed its fixture join and price checks.
async function readPublishedQuotes() {
  const index = new Map();
  const seen = new Set();
  try {
    const response = await fetch('../index.html',{cache:'no-store',signal:AbortSignal.timeout(10000)});
    if (!response.ok) return index;
    const page = new DOMParser().parseFromString(await response.text(),'text/html');
    const template = page.querySelector('#vw-published-prices');
    const now = Date.now();
    const history = readStorage(quoteKey, {});
    const next = {};
    for (const record of template?.content.children || []) {
      const key = record.dataset.fixture;
      if (!key?.startsWith('football:')) continue;
      if (seen.has(key)) { index.delete(key); delete next[key]; continue; }
      seen.add(key);
      const [observed,checked,expiry] = [...record.querySelectorAll('time')].map(time => Date.parse(time.dateTime));
      const expires = Number(record.dataset.expires);
      if (!(observed <= checked && checked <= now && expires > now && expires === expiry &&
          expires <= observed + 1800000)) continue;
      const prices = [...record.querySelectorAll('li')].map(li => /^(Home|Draw|Away) (\d+(?:\.\d+)?)$/.exec(li.textContent));
      if (prices.length !== 3 || prices.some(price => !price || Number(price[2]) <= 1 || Number(price[2]) > 10000) ||
          new Set(prices.map(price => price[1])).size !== 3) continue;
      const sides = Object.fromEntries(prices.map(([,side,price]) => [side.toLowerCase(),Number(price)]));
      const prior = history[key];
      const movement = {};
      for (const [side,price] of Object.entries(sides)) {
        const previous = prior?.movement?.[side];
        movement[side] = prior?.observed <= observed && previous
          ? prior.sides?.[side] === price || prior.observed === observed
            ? previous
            : {at:observed,from:prior.sides[side]}
          : {at:observed};
      }
      next[key] = {observed,sides,movement};
      index.set(key,{observed,checked,expires,sides,movement});
    }
    for (const [key,entry] of Object.entries(history)) {
      if (!Object.hasOwn(next,key) && entry?.observed > now - 86400000) next[key] = entry;
    }
    try { localStorage.setItem(quoteKey,JSON.stringify(next)); } catch {}
  } catch {}
  return index;
}

function renderMarket(panel,event,leader,stamp,model) {
  panel.replaceChildren();
  add(panel,'h3','Model & market');
  add(panel,'p','Model estimate · ' + pct(leader.probability) + ' · ' + model + ' · ' + formatTime(stamp));
  if (leader.probability > 0 && event.model?.probabilityKind !== 'EXPERIMENTAL_CONTEXT_WEIGHT')
    add(panel,'p','Model-implied fair odds · ' + (1 / leader.probability).toFixed(2) + ' · Experimental');
  const key = event.sport === 'football' ? 'football:' + JSON.stringify([event.league,
    ...event.participants.map(participant => participant.name),new Date(event.startUTC).toISOString()]) : null;
  const quote = quotes.get(key);
  const price = quote?.sides[leader.id];
  if (!price || quote.expires <= Date.now()) {
    add(panel,'p','No fresh published quote for this outcome.');
    return;
  }
  add(panel,'p','Observed price · ' + price.toFixed(2) + ' · Sky Bet via The Odds API · Soccer 1X2 (h2h)');
  add(panel,'p','Price observed ' + formatTime(quote.observed) + ' · Source checked ' + formatTime(quote.checked));
  const move = quote.movement[leader.id];
  add(panel,'p',Number.isFinite(move.from)
    ? 'Last change observed ' + formatTime(move.at) + ' · ' + move.from.toFixed(2) + ' → ' + price.toFixed(2)
    : 'First observed on this device ' + formatTime(move.at));
  add(panel,'small','Exact bookmaker settlement is unconfirmed. Expected value is unavailable.');
  setTimeout(() => {
    if (panel.isConnected) renderMarket(panel,event,leader,stamp,model);
  },Math.max(1,quote.expires-Date.now()+1));
}

function render() {
  const root = $('charts');
  root.replaceChildren();
  const from = $('from').value, to = $('to').value, now = Date.now();
  $('period').textContent = [from,to].filter((value,index) => value && (index === 0 || value !== from))
    .map(value => new Intl.DateTimeFormat('en-GB',{day:'numeric',month:'short',timeZone:'UTC'}).format(new Date(value))).join(' – ') + ' · UK time';
  if (!from || !to || from > to) {
    add(root,'p','Choose a valid date range.');
    return;
  }
  const selected = sportSelection, competition = $('competition').value;
  try { localStorage.setItem(filterKey,JSON.stringify({sport:selected,range:rangeSelection,from,to})); } catch {}
  for (const [sport,label] of Object.entries(sportNames)) {
    if (sport === 'all' || (selected !== 'all' && sport !== selected)) continue;
    const upcoming = events.filter(event => event.sport === sport && (!$('watched-only').checked || watched.has(event.id)) && (!competition || event.competition === competition) && Date.parse(event.startUTC) > now &&
      engine.day(event.startUTC) >= from && engine.day(event.startUTC) <= to &&
      !/CANCEL|ABANDON|VOID|FINAL|FINISH|WEIGHEDIN/i.test(event.providerStatus || ''));
    const rows = upcoming.map(event => estimate(event,now)).filter(Boolean)
      .sort((a,b) => ($('sort').value === 'estimate' ? b.leader.probability - a.leader.probability : 0) ||
        Date.parse(a.event.startUTC) - Date.parse(b.event.startUTC));
    const section = add(root,'section');
    const heading = add(section,'div',undefined,'section-heading');
    add(heading,'h2',label);
    if (sport === 'racing' && selected === 'racing') {
      const replay = add(section,'details',undefined,'evidence racing-replay');
      add(replay,'summary','November replay · 76/118 top three (64.4%)');
      add(replay,'p','One paper pick per race · 44 first, 11 second, 21 third.');
      add(replay,'p','The 118-race sample was selected after reviewing November results, including the Southwell exclusion. The full November replay had 113 top-three finishes from 206 races (54.9%).');
      add(replay,'p','Upcoming rows use the published racing context forecast. The November shortlist and filters still need to be reproduced before they can be applied to new races.');
    }
    if (!rows.length) add(section,'p',upcoming.length ? upcoming.length + ' upcoming · Estimates unavailable' : sport === 'tennis' ? 'No upcoming player matchups in the published feed.' : 'No upcoming fixtures in these dates.');
    for (const row of rows.slice(0,selected === 'all' ? 5 : rows.length)) {
      const {event,leader,choices,stamp,model} = row;
      const fixture = add(section,'article',undefined,'fixture');
      const detail = add(fixture,'details');
      const previous = changes.get(JSON.stringify([event.id,leader.id,leader.market,model]));
      const shift = (leader.probability - previous) * 100;
      const summary = add(detail,'summary',undefined,'fixture-summary');
      add(summary,'span',event.name,'fixture-name');
      add(summary,'time',kickoffText.format(new Date(event.startUTC)),'kickoff').dateTime = event.startUTC;
      add(summary,'span',leader.label,'leader');
      const bar = add(summary,'meter');
      bar.max = 1;
      bar.value = leader.probability;
      bar.setAttribute('aria-label',leader.label + ' model estimate');
      add(summary,'strong',pct(leader.probability),'percentage');
      add(summary,'small',previous === undefined ? '—' : (shift > 0 ? '↑ ' : '↓ ') + Math.abs(shift).toFixed(1) + ' pp','movement');
      const body = add(detail,'div',undefined,'fixture-body');
      if (sport === 'racing') {
        const close = RaceCards.contextChoices(choices.map(choice => ({
          ...choice, model_probability:choice.probability
        })));
        const ordinals = ['1st','2nd','3rd'];
        for (const [index,choice] of close.entries())
          add(body,'p',ordinals[index] + ' choice · ' + choice.label + ' · ' + pct(choice.probability) + ' model weight');
      }
      const watch = add(document.createDocumentFragment(),'button',watched.has(event.id) ? 'Watching' : 'Watch');
      watch.type = 'button';
      watch.setAttribute('aria-label','Watch ' + event.name);
      watch.setAttribute('aria-pressed',String(watched.has(event.id)));
      watch.addEventListener('click',() => {
        if (watched.has(event.id)) watched.delete(event.id);
        else watched.add(event.id);
        try { localStorage.setItem(watchKey,JSON.stringify([...watched])); } catch {}
        watch.textContent = watched.has(event.id) ? 'Watching' : 'Watch';
        watch.setAttribute('aria-pressed',String(watched.has(event.id)));
        if ($('watched-only').checked) render();
      });
      const participants = choices.filter(choice => !['draw','tie'].includes(choice.id));
      if (participants.length) {
        const form = add(body,'div',undefined,'form');
        const select = add(add(form,'label','Recent results for '),'select');
        for (const choice of participants) add(select,'option',choice.label).value = choice.id;
        const history = add(form,'div');
        const show = () => {
          history.replaceChildren();
          renderHistory(history,event,participants.find(choice => choice.id === select.value));
        };
        select.addEventListener('change',show);
        detail.addEventListener('toggle',() => {
          if (detail.open && !history.childElementCount) show();
        });
      }
      const evidence = add(body,'details',undefined,'evidence');
      add(evidence,'summary','Model & market');
      const market = add(evidence,'div');
      renderMarket(market,event,leader,stamp,model);
      evidence.append(watch);
      add(evidence,'p',choices.map(choice => choice.label + ' ' + pct(choice.probability)).join(' · '));
      if (previous !== undefined) add(body.querySelector('.form') || body,'p','Estimate moved ' + pct(previous) + ' → ' + pct(leader.probability) + ' · Reason unavailable.');

    }
    if (sport === 'racing' || sport === 'tennis') {
      const ranked = new Set(rows.map(row => row.event.id));
      const unranked = upcoming.filter(event => !ranked.has(event.id))
        .sort((a,b) => Date.parse(a.startUTC) - Date.parse(b.startUTC));
      if (unranked.length) {
        const schedule = add(section,'details',undefined,'evidence racing-replay');
        add(schedule,'summary','Schedule · ' + unranked.length + ' without estimates');
        schedule.open = !rows.length;
        const list = add(schedule,'ul',undefined,'schedule-list');
        for (const event of unranked) {
          const item = add(list,'li');
          add(item,'span',event.name);
          add(item,'time',kickoffText.format(new Date(event.startUTC))).dateTime = event.startUTC;
          add(item,'small',event.futureScheduleOnly || event.provisionalEntry ? 'Declarations unverified' :
            event.predictionStatus?.label || 'Estimate unavailable');
        }
      }
    }
    if (sport === 'tennis' && !$('watched-only').checked && !competition) {
      const days = documents['other-sports-data.json']?.sports?.tennis?.tournament_schedule_days || [];
      const today = engine.day(new Date(now).toISOString());
      const entries = days.filter(day => day.date >= today && day.date >= from && day.date <= to)
        .flatMap(day => (day.tournaments || []).filter(tournament => tournament.verification === 'SOURCE_OBSERVED_TOURNAMENT_ONLY')
          .map(tournament => ({date:day.date,name:tournament.name})));
      if (entries.length) {
        const schedule = add(section,'details',undefined,'evidence racing-replay');
        add(schedule,'summary','Tournament calendar');
        schedule.open = !upcoming.length;
        const list = add(schedule,'ul',undefined,'schedule-list');
        for (const entry of entries) add(list,'li',entry.date + ' · ' + entry.name + ' · Tournament only');
      }
    }
  }
}

async function refresh() {
  $('refresh').disabled = true;
  $('status').textContent = 'Checking published snapshots…';
  try {
    const pendingQuotes = readPublishedQuotes();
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
    quotes = await pendingQuotes;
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
  const sport = sportSelection;
  const values = [...new Set(events.filter(event => sport === 'all' || event.sport === sport)
    .map(event => event.competition).filter(Boolean))].sort();
  menu.replaceChildren();
  add(menu,'option','All competitions').value = '';
  for (const value of values) add(menu,'option',value).value = value;
  menu.value = values.includes(previous) ? previous : '';
}

dateRange();
const filter = readStorage(filterKey,{});
if (Object.hasOwn(sportNames,filter.sport)) sportSelection = filter.sport;
if (['0','1','6','custom'].includes(filter.range)) {
  rangeSelection = filter.range;
  if (rangeSelection === 'custom') {
    $('from').value = filter.from;
    $('to').value = filter.to;
  } else dateRange();
}
function syncControls() {
  for (const button of $('sports').children) button.setAttribute('aria-pressed',String(button.dataset.sport === sportSelection));
  for (const button of $('dates').children) button.setAttribute('aria-pressed',String(button.dataset.range === rangeSelection));
  $('custom-dates').hidden = rangeSelection !== 'custom';
}
for (const [value,label] of Object.entries(sportNames)) {
  const button = add($('sports'),'button',label);
  button.type = 'button';
  button.dataset.sport = value;
  button.addEventListener('click',() => {
    sportSelection = value;
    syncControls();
    updateCompetitions();
    render();
  });
}
for (const button of $('dates').children) button.addEventListener('click',() => {
  rangeSelection = button.dataset.range;
  syncControls();
  if (rangeSelection !== 'custom') dateRange();
  render();
});
$('competition').addEventListener('change',render);
$('sort').addEventListener('change',render);
$('watched-only').addEventListener('change',render);
for (const id of ['from','to']) $(id).addEventListener('change',render);
$('refresh').addEventListener('click',refresh);
syncControls();
refresh();
