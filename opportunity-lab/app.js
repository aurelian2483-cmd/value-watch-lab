'use strict';
(() => {
 const $=id=>document.getElementById(id);
 const root=new URL('../',document.currentScript.src);
 const ukDate=new Intl.DateTimeFormat('en-CA',{timeZone:'Europe/London',year:'numeric',month:'2-digit',day:'2-digit'});
 const ukTime=new Intl.DateTimeFormat('en-GB',{timeZone:'Europe/London',hour:'2-digit',minute:'2-digit',day:'numeric',month:'short'});
 const today=ukDate.format(new Date());
 const FETCH_TIMEOUT_MS=15000;
 $('today-label').textContent=new Intl.DateTimeFormat('en-GB',{timeZone:'Europe/London',weekday:'long',day:'numeric',month:'long',year:'numeric'}).format(new Date())+' · UK time';
 const validDoc=d=>!!(d&&d.research_only===true&&d.model_validation==='UNVALIDATED'&&d.publication_gate==='BLOCKED');
 const localDay=t=>{const n=Date.parse(t||'');return Number.isFinite(n)?ukDate.format(new Date(n)):''};
 const safeNum=x=>typeof x==='number'&&Number.isFinite(x);
 const pct=x=>(x*100).toFixed(1)+'%';
 const fmtAge=t=>Number.isFinite(Date.parse(t))?ukTime.format(new Date(t))+' UK':'time unavailable';
 const showError=m=>{$('page-error').hidden=false;$('page-error').textContent=m;$('overall-status').textContent='Research load incomplete'};
 const fetchJSON=async name=>{
   const controller=new AbortController();
   const timer=setTimeout(()=>controller.abort(),FETCH_TIMEOUT_MS);
   try{
     const res=await fetch(new URL(name,root),{cache:'no-store',signal:controller.signal});
     if(!res.ok)throw Error(name+' unavailable ('+res.status+')');
     const doc=await res.json();
     if(!validDoc(doc))throw Error(name+' failed research safeguards');
     return doc;
   }catch(e){
     if(e&&e.name==='AbortError')throw Error(name+' timed out after '+(FETCH_TIMEOUT_MS/1000)+' seconds');
     throw e;
   }finally{clearTimeout(timer)}
 };
 function node(tag,text,cls){const e=document.createElement(tag);if(text!==undefined)e.textContent=String(text);if(cls)e.className=cls;return e}
 function rowMetric(parent,label,value){const d=node('div',undefined,'gate-metric');d.append(node('span',label),node('strong',value));parent.append(d)}
 function buildFootball(doc){
   const rows=Array.isArray(doc.upcoming_fixtures)?doc.upcoming_fixtures:[];
   return rows.filter(r=>localDay(r.kickoff_utc)===today&&Date.parse(r.kickoff_utc)>Date.now())
     .map(r=>{const m=r.current_season_comparison||r.football_data_season_comparison;const probs=m?[m.prob_home,m.prob_draw,m.prob_away]:[];
       if(!m||probs.length!==3||!probs.every(p=>safeNum(p)&&p>=0&&p<=1))return null;
       const names=[r.home+' win','Draw',r.away+' win'],idx=probs.indexOf(Math.max(...probs));
       return {sport:'Football',event:r.home+' vs '+r.away,market:names[idx],probability:probs[idx],fairOdds:1/probs[idx],detail:'Current-season venue sample: '+(m.home_venue_matches??'?')+' home / '+(m.away_venue_matches??'?')+' away · '+(m.small_sample?'small sample':'sample size not flagged small')),freshness:m.observed_at_utc||doc.generated_at_utc,blocker:'Unvalidated estimate · no matched odds · team-news/lineup verification absent from this feed',start:r.kickoff_utc}};
     }).filter(Boolean);
 }
 function buildRacing(raceDoc,forecastDoc){
   const races=(raceDoc.races||[]).filter(r=>localDay(r.startUTC)===today&&Date.parse(r.startUTC)>Date.now());
   const forecasts=forecastDoc.forecasts||[];
   const byId=new Map(forecasts.filter(f=>f&&typeof f.race_id==='string').map(f=>[String(f.race_id),f]));
   const results=[];
   for(const race of races){
     const f=byId.get(String(race.race_id));if(!f)continue;
     const active=new Set((race.runners||[]).filter(h=>h.active_runner===true&&h.runner_status==='RUNNER').map(h=>String(h.horse_id)));
     const runners=(f.runners||[]).filter(h=>active.has(String(h.horse_id))).map(h=>({name:h.name||h.runner_name,prob:h.model_probability??h.win_probability??h.probability,usable:h.context_features?.usable_runs??h.form?.usable_runs})).filter(h=>h.name&&safeNum(h.prob)&&h.prob>0&&h.prob<1);
     if(!runners.length)continue;
     runners.sort((a,b)=>b.prob-a.prob);
     const h=runners[0];
     results.push({sport:'Horse racing',event:(race.racecourse||f.racecourse)+' · '+(race.name||f.race_name),market:h.name+' to win',probability:h.prob,fairOdds:1/h.prob,detail:'Active runner · '+(h.usable??'unknown')+' usable form runs · experimental context model',freshness:f.generated_at_utc||forecastDoc.generated_at_utc,blocker:'Unvalidated forecast · no matched price · verify final runner, going and non-runners',start:race.startUTC});
   }
   return results;
 }
 function fresh(doc,hours){const age=Date.now()-Date.parse(doc.generated_at_utc||'');return Number.isFinite(age)&&age>=0&&age<=hours*3600000}
 function renderCandidates(rows){
   rows.sort((a,b)=>b.probability-a.probability);
   const shortlist=rows.slice(0,10),target=$('candidate-list');target.replaceChildren();
   if(!shortlist.length){target.append(node('div','No upcoming events with usable probability forecasts passed today’s basic source checks. The funnel returns PASS instead of filling the list.','empty-state'));$('shortlist-count').textContent='0 leads';$('shortlist-note').textContent='No picks were forced. Check again after the next source refresh.';return}
   shortlist.forEach((c,i)=>{const card=node('article',undefined,'candidate');const rank=node('div',String(i+1).padStart(2,'0'),'rank');const main=node('div');const title=node('h3',c.event);const sub=node('p',c.sport+' · '+fmtAge(c.start)+' · '+c.market);const block=node('div',c.blocker,'candidate-blocker');main.append(title,sub,block);const value=node('div',undefined,'candidate-metric');value.append(node('strong',pct(c.probability)),node('span','experimental estimate'),node('span','Model line '+c.fairOdds.toFixed(2)));card.append(rank,main,value);target.append(card)});
   $('shortlist-count').textContent=shortlist.length+' research lead'+(shortlist.length===1?'':'s');
   $('shortlist-note').textContent='Sorted by experimental model probability, not by value. This is a research shortlist—not a betting ranking. '+(rows.length>10?(rows.length-10)+' more events remain in the evidence pool.':'');
 }
 async function run(){
   $('overall-status').textContent='Loading today’s football and racing snapshots…';
   const names=['football-expanded-data.json','racing-research-data.json','horse-predictions-data.json'];
   const results=await Promise.allSettled(names.map(fetchJSON));
   const docs={};results.forEach((r,i)=>{if(r.status==='fulfilled')docs[names[i]]=r.value});
   const problems=results.map((r,i)=>r.status==='rejected'?names[i]+': '+r.reason.message:null).filter(Boolean);
   const football=docs['football-expanded-data.json'],racing=docs['racing-research-data.json'],horse=docs['horse-predictions-data.json'];
   const fRows=football?buildFootball(football):[],rRows=racing&&horse?buildRacing(racing,horse):[];
   const fTotal=football?(football.upcoming_fixtures||[]).filter(r=>localDay(r.kickoff_utc)===today&&Date.parse(r.kickoff_utc)>Date.now()).length:0;
   const rTotal=racing?(racing.races||[]).filter(r=>localDay(r.startUTC)===today&&Date.parse(r.startUTC)>Date.now()).length:0;
   const validSources=[football,racing,horse].filter(Boolean).length;
   $('stage-one-count').textContent=(fTotal+rTotal)+' events';
   $('slate-metrics').replaceChildren();
   [['Football',fTotal],['Horse races',rTotal],['Published feeds',validSources+'/3']].forEach(([a,b])=>{const d=node('div',undefined,'metric');d.append(node('small',a),node('strong',b));$('slate-metrics').append(d)});
   $('source-times').textContent='Football snapshot '+(football?fmtAge(football.generated_at_utc):'unavailable')+' · Racing '+(racing?fmtAge(racing.generated_at_utc):'unavailable')+' · Horse model '+(horse?fmtAge(horse.generated_at_utc):'unavailable');
   $('stage-two-count').textContent=(fRows.length+rRows.length)+' with forecasts';
   $('evidence-metrics').replaceChildren();
   rowMetric($('evidence-metrics'),'Upcoming football events',fTotal);
   rowMetric($('evidence-metrics'),'Upcoming races',rTotal);
   rowMetric($('evidence-metrics'),'Forecasts available',fRows.length+rRows.length);
   const freshOk=(!football||fresh(football,36))&&(!racing||fresh(racing,6))&&(!horse||fresh(horse,6));
   $('evidence-note').textContent=(freshOk?'Snapshot age is within the desk’s freshness window. ':'At least one snapshot is stale or time-invalid. ')+(fTotal+rTotal-(fRows.length+rRows.length))+' event(s) lack a usable forecast. Injury/news checks are not included in these feeds.';
   $('stage-three-count').textContent=(fRows.length+rRows.length)+' probability estimates';
   $('math-metrics').replaceChildren();
   [['Football estimates',fRows.length],['Racing estimates',rRows.length],['Validated models','0']].forEach(([a,b])=>{const d=node('div',undefined,'math-card');d.append(node('span',a),node('strong',b));$('math-metrics').append(d)});
   const freshPrices=0;
   $('ev-state').textContent=freshPrices?'Price check available':'PASS · no current price set';
   $('arb-state').textContent='PASS · no cross-book outcome set';
   renderCandidates([...fRows,...rRows]);
   $('overall-status').textContent=problems.length?'Partial feed · '+problems.length+' source issue(s)':'Automatic scan complete · published snapshots only';
   if(problems.length)showError(problems.join(' · '));
 }
 run().catch(e=>showError('The automatic scan could not finish: '+e.message));
})();