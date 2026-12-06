'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');

const appPath=path.join(__dirname,'../opportunity-lab/app.js');
const app=fs.readFileSync(appPath,'utf8');
new vm.Script(app,{filename:'opportunity-lab/app.js'});

const NOW=Date.parse('2026-12-06T10:00:00Z');
class FixedDate extends Date {
  constructor(...args){super(...(args.length?args:[NOW]))}
  static now(){return NOW}
}
const stamp=new Date(NOW-10*60*1000).toISOString();
const kickoff=new Date(NOW+60*60*1000).toISOString();
const guard={research_only:true,model_validation:'UNVALIDATED',publication_gate:'BLOCKED'};
const feeds={
  'football-expanded-data.json':{...guard,generated_at_utc:stamp,upcoming_fixtures:[{home:'Example FC',away:'Sample United',kickoff_utc:kickoff,current_season_comparison:{prob_home:.5,prob_draw:.3,prob_away:.2,home_venue_matches:8,away_venue_matches:7,small_sample:true,observed_at_utc:stamp}}]},
  'racing-research-data.json':{...guard,generated_at_utc:stamp,races:[{race_id:'race-1',racecourse:'Example Park',name:'Test Stakes',startUTC:kickoff,runners:[{horse_id:'horse-1',name:'Test Runner',active_runner:true,runner_status:'RUNNER'}]}]},
  'horse-predictions-data.json':{...guard,generated_at_utc:stamp,forecasts:[{race_id:'race-1',generated_at_utc:stamp,runners:[{horse_id:'horse-1',name:'Test Runner',model_probability:.4,context_features:{usable_runs:4}}]}]}
};

function element(){
  return {
    children:[],className:'',hidden:false,_text:'',
    get textContent(){return this._text+this.children.map(x=>x.textContent||'').join(' ')},
    set textContent(v){this._text=String(v);this.children=[]},
    append(...items){this.children.push(...items)},
    replaceChildren(...items){this.children=[...items];this._text=''}
  };
}
async function execute({failName=null,hangName=null,fastTimeout=false}={}){
  const elements=new Map();
  const document={
    currentScript:{src:'https://aurelian2483-cmd.github.io/value-watch-lab/opportunity-lab/app.js?v=funnel-3'},
    createElement:()=>element(),
    getElementById(id){if(!elements.has(id))elements.set(id,element());return elements.get(id)}
  };
  const calls=[];
  const fetch=async(url,options={})=>{
    const u=new URL(url),name=u.pathname.split('/').pop();
    calls.push({url:u.href,cache:options.cache});
    if(u.origin!=='https://aurelian2483-cmd.github.io'||!u.pathname.startsWith('/value-watch-lab/'))throw Error('unexpected feed base: '+u.href);
    if(name===failName)throw Error('simulated network failure');
    if(name===hangName)return new Promise((resolve,reject)=>{
      options.signal.addEventListener('abort',()=>{const e=new Error('aborted');e.name='AbortError';reject(e)},{once:true});
    });
    if(!feeds[name])throw Error('unexpected feed '+name);
    return {ok:true,json:async()=>feeds[name]};
  };
  const schedule=(fn,ms,...args)=>setTimeout(fn,fastTimeout&&ms===15000?0:ms,...args);
  vm.runInNewContext(app,{document,fetch,URL,Intl,Date:FixedDate,AbortController,setTimeout:schedule,clearTimeout,console});
  const deadline=Date.now()+1000;
  while(Date.now()<deadline){
    const status=elements.get('overall-status')?.textContent||'';
    if(status.startsWith('Automatic scan complete')||status.startsWith('Partial feed')||status==='Research load incomplete')break;
    await new Promise(resolve=>setTimeout(resolve,5));
  }
  return {elements,calls};
}
(async()=>{
  const ok=await execute();
  assert.equal(ok.elements.get('today-label').textContent,'Sunday, 6 December 2026 · UK time');
  assert.equal(ok.elements.get('stage-one-count').textContent,'2 events');
  assert.equal(ok.elements.get('stage-two-count').textContent,'2 with forecasts');
  assert.equal(ok.elements.get('shortlist-count').textContent,'2 research leads');
  assert.equal(ok.elements.get('candidate-list').children.length,2);
  assert.equal(ok.elements.get('overall-status').textContent,'Automatic scan complete · published snapshots only');
  assert.equal(ok.calls.length,3);
  assert(ok.calls.every(x=>x.cache==='no-store'));

  const partial=await execute({failName:'horse-predictions-data.json'});
  assert.equal(partial.elements.get('shortlist-count').textContent,'1 research lead');
  assert.equal(partial.elements.get('overall-status').textContent,'Research load incomplete');
  assert(partial.elements.get('page-error').textContent.includes('horse-predictions-data.json'));

  const timed=await execute({hangName:'racing-research-data.json',fastTimeout:true});
  assert.equal(timed.elements.get('overall-status').textContent,'Research load incomplete');
  assert(timed.elements.get('page-error').textContent.includes('timed out after 15 seconds'));
  assert.notEqual(timed.elements.get('stage-one-count').textContent,'Loading');
  console.log('Opportunity funnel checks passed: script parses, full football/racing render works, partial-feed failures surface, and stalled requests time out.');
})().catch(e=>{console.error(e);process.exitCode=1});
