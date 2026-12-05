'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const home=fs.readFileSync('index.html','utf8'),analyst=fs.readFileSync('analyst/index.html','utf8');
const homeJs=fs.readFileSync('pro-home.js','utf8'),analystJs=fs.readFileSync('analyst/app.js','utf8');
const css=fs.readFileSync('pro-design.css','utf8'),analystCss=fs.readFileSync('analyst/style.css','utf8');
new vm.Script(homeJs);new vm.Script(analystJs);
for(const id of ['events','slip-panel','slip-tabs','weekly-wildcard','search','generate','fresh-daily-slips-panel','stake','freeze','export','sport-nav']){
 assert(home.includes('id="'+id+'"'),'Existing functional control changed: '+id);
}
assert(home.includes('analyst/')&&home.includes('pro-landing')&&home.includes('data-pro-slot="4"'));
assert(home.includes('paper-lab/desk-compact-20261116.js'),'Existing desk engine must be retained');
assert(home.includes('paper-lab/engine.js'),'Existing calculations must be retained');
assert(home.includes('paper-lab/store.js'),'Existing persisted slip format must be retained');
assert(home.includes('pro-home.js?v=')&&home.includes('pro-design.css?v=')&& !home.includes('darts/home-preview.js'));
for(const id of ['pro-featured-rows','pro-featured-status','pro-market-feeds','pro-feature-prev','pro-feature-next','pro-feature-refresh','pro-feature-page'])assert(home.includes('id="'+id+'"'));
assert(!home.includes('pro-darts-preview-summary') && !home.includes('data-pro-count="darts"') && !home.includes('href="./darts/"'),'Darts archive is not a homepage destination');
assert(analyst.includes('<option value="darts">Darts</option>')&&fs.existsSync('darts/index.html')&&fs.existsSync('rugby/index.html'),'Archived sports remain available directly');
assert(home.includes('Research Across')&&home.includes('href="./analyst/"'));
assert(home.includes('pro-sources.js?v=')&&analyst.includes('../pro-sources.js?v='));
assert(homeJs.includes('Sources.summarize')&&homeJs.includes('Sources.featuredOrder')&&homeJs.includes('No verified bookmaker odds'));
assert(analystJs.includes('Sources.summarize')&&analystJs.includes('Sources.load'));
assert(require('fs').readFileSync('pro-sources.js','utf8').includes("publication_gate==='BLOCKED'"));
assert(!home.includes('ROI +11.6%')&&!home.includes('+12.4%')&&!home.includes('Napoli vs Lazio'),'Reference image samples must not become production content');
assert(home.includes('pro-hero-arena')&&home.includes('pro-arena-nfl')&&home.includes('Four Sports'),'Reference hero must reflect the four sports shown on the homepage');
assert(css.includes('@media(max-width:460px)')&&css.includes('prefers-reduced-motion'));
for(const id of ['calibration-sample','calibration-brier','calibration-logloss','calibration-models','calibration-status'])assert(analyst.includes('id="'+id+'"'),'Missing archival evidence diagnostic: '+id);
assert(analystJs.includes('DESCRIPTIVE_ONLY_NOT_MODEL_VALIDATION')&&analystJs.includes('INSUFFICIENT_SAMPLE'));
assert(!analyst.includes('78%')&&!analyst.includes('+11.6%'));
for(const id of ['metric-events','analyst-events','filter-sport','filter-range','filter-evidence','source-status','sport-bars','sport-overview','takeaways','history-output','results-count']){
 assert(analyst.includes('id="'+id+'"'),'Missing interactive analyst component: '+id);
}
assert(analyst.includes('UNVALIDATED')&&analyst.includes('BLOCKED'));
assert(analyst.includes('Verified ROI</small><strong>Unavailable'));
assert(analyst.includes('Calibrated EV</small><strong>Unavailable'));
assert(analyst.includes('Sky Bet odds'));
assert(!analyst.includes('82%')&&!analyst.includes('Napoli vs Lazio')&&!analyst.includes('+6.9%'));
assert(!analystJs.includes('localStorage')&&!analystJs.includes('post('),'Analyst must never mutate user slips or external accounts');
for(const source of ['research-dashboard-data.json','racing-research-data.json','other-sports-data.json','research-history.json'])assert(require('fs').readFileSync('pro-sources.js','utf8').includes(source));
assert(analystJs.includes('Sources.summarize')&&analystJs.includes('Sources.load'));
assert(analyst.includes('tabindex="0" role="region"'));

assert(css.includes('@media(max-width:760px)')&&analystCss.includes('@media(max-width:490px)'));
console.log('PASS: reference-based Pro homepage/Analyst layout, real-data safeguards, retained paper controls and responsive views');
