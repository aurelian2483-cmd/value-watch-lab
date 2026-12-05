(function(root,factory){if(typeof module==='object'&&module.exports)module.exports=factory();else root.DailyRaceWatch=factory();})(globalThis,function(){
'use strict';
const root=globalThis;
const specs=[['racing','racing-research-data.json'],['racing-future','racing-future-data.json'],['racing-context','horse-predictions-data.json'],['community','racing-research/source-observations.json']];
const GB=new Set(['GB','GBR','UK','ENG','SCO','WAL','NIR']);
const gb=r=>GB.has(String(r?.country||r?.source_country||'').toUpperCase());
const start=r=>r.startUTC||r.scheduled_start_time_utc;
const rawId=r=>String(r.race_id||'')+'|'+Date.parse(start(r));
const safe=d=>d?.research_only===true&&d.model_validation==='UNVALIDATED'&&d.publication_gate==='BLOCKED';
function link(v){try{const u=new URL(v);return u.protocol==='https:'&&!u.username&&!u.password?u.href:'';}catch{return '';}}
function contextLeads(ev){
 if(ev?.model?.probabilityKind!=='EXPERIMENTAL_CONTEXT_WEIGHT')return new Map();
 const order=ev.choices.filter(c=>typeof c.probability==='number'&&c.probability>0).sort((a,b)=>b.probability-a.probability);
 const m=new Map(); const a=order[0],b=order[1],c=order[2];
 if(a&&(!b||a.probability>b.probability))m.set(a.id,'Context rank 1');
 if(a&&b&&a.probability>b.probability&&(!c||b.probability>c.probability))m.set(b.id,'Context rank 2');
 return m;
}
function validMarket(m,seen,off,now){
 return m?.bookmaker==='Sky Bet'&&m?.status==='COMPLETE_SOURCE_OBSERVATION'&&m.executable_verified===false&&Array.isArray(m.quotes)&&m.quotes.some(q=>typeof q.decimal==='number'&&q.decimal>1)&&Number.isFinite(seen)&&seen<=now&&seen<off;
}
function makeWatch(docs,api,now){
 const raw=new Map(),seenMarkets=new Map(),feeds=[],community=docs.community?.schema_version===1&&Array.isArray(docs.community.entries)&&docs.community.entries.length<=10000?docs.community.entries:[];
 for(const [kind,path] of specs){const d=docs[kind];if(kind==='community'||!safe(d)||!Number.isFinite(Date.parse(d.generated_at_utc))||Date.parse(d.generated_at_utc)>now)continue;
   if(kind==='racing-context'){feeds.push({kind,path,document:d});continue;}
   const subset=(Array.isArray(d.races)?d.races:[]).filter(r=>gb(r)&&r.race_id&&Number.isFinite(Date.parse(start(r))));
   for(const r of subset){
    const id=rawId(r);if(kind==='racing'||!raw.has(id))raw.set(id,r);
    const m=r.market_observation,t=Date.parse(m?.observed_at_utc);
    if(validMarket(m,t,Date.parse(start(r)),now)&&(!seenMarkets.has(id)||t>seenMarkets.get(id).seen))seenMarkets.set(id,{m,seen:t});
   }
   feeds.push({kind,path,document:{...d,races:subset}});
 }
 const grouped=new Map();for(const t of community){const id=String(t.race_id);if(!grouped.has(id))grouped.set(id,[]);grouped.get(id).push(t);}
 const normal=new Map(api.normalize(feeds,now).filter(e=>e.sport==='racing').map(e=>[String(e.providerEventId)+'|'+Date.parse(e.startUTC),e]));
 return Array.from(raw,([id,r])=>{
   const off=Date.parse(start(r)),ev=normal.get(id),m=seenMarkets.get(id)?.m,seen=seenMarkets.get(id)?.seen;
   const quoteOK=Boolean(m);
   const quotes=new Map((quoteOK&&Array.isArray(m.quotes)?m.quotes:[]).filter(q=>typeof q.decimal==='number'&&q.decimal>1).map(q=>[String(q.horse_id),q.decimal]));
   const active=Array.isArray(r.runners)?r.runners.filter(x=>x.active_runner===true&&x.runner_status==='RUNNER'):[];
   const tags=new Map(),ranks=off>now+300000?contextLeads(ev):new Map();
   if(ev&&off>now+300000&&ev.status?.selectable===true&&runnersMatch(ev,active)){
    const tips=(grouped.get(String(ev.providerEventId))||[]).filter(t=>t.stance==='support'&&api.eligible(t,ev)).map(t=>{
      const choice=ev.choices.find(c=>c.label.trim().toLowerCase()===String(t.horse).trim().toLowerCase());
      return choice&&{choiceId:choice.id,type:t.group,sourceUrl:t.url,observedAt:t.observed_at_utc,sourceSelectionObserved:t.extraction_method!=='RANKED_RACECARD_VERDICT_V1'&&t.verification!=='PRIMARY_POST_CAPTURED',
       ...api.availability(t,ev,now),publisher:t.publisher,sourceIdentity:t.source_identity,author:t.author,publishedAt:t.published_at_utc||t.publication_date,...api.community(t,ev,now)};
    }).filter(Boolean);
    for(const c of ev.choices){const g=api.evaluate({...ev,communityTips:tips},c,now);const l=[];
      if(g.green==='PROVISIONAL')l.push(g.greenBasis==='PUBLISHER_BETTING_FORECAST'?'Forecast favourite':'Shortest observed price');
      if(g.yellow==='EXPERIMENTAL_AGREEMENT'||g.yellow==='MULTI_USER_CONSENSUS')l.push('Experimental agreement · unverified');
      else if(['VERIFIED','EXPERIMENTAL'].includes(g.blue))l.push('Experimental source leader');
      if(ranks.has(c.id))l.push(ranks.get(c.id));if(l.length)tags.set(c.id,l);
    }
   }
   const runners=active.map(h=>{const k=String(h.horse_id);return {id:k,name:h.name,odds:quotes.get(k)??null,labels:tags.get(k)||[]};}).filter(h=>h.id&&typeof h.name==='string');
   const withdrawn=(r.runners||[]).filter(h=>['NONRUNNER','WITHDRAWN'].includes(h.runner_status)).map(h=>h.name).filter(n=>typeof n==='string');
   const highlighted=runners.filter(h=>h.labels.length).sort((a,b)=>score(b)-score(a));
   return {id,off,name:r.name||r.race_name||'Racecard',course:r.racecourse||r.venue,source:link(r.runner_source||r.source||r.source_url),quoteSource:quoteOK?link(m.source):'',seen:quoteOK?seen:null,runners,withdrawn,highlighted,started:off<=now,cutoff:off<=now+300000,stale:quoteOK&&now-seen>=1800000};
 }).sort((a,b)=>a.off-b.off||a.course.localeCompare(b.course));
}
function score(r){return r.labels.reduce((n,x)=>n+(x.startsWith('Experimental agreement')?10:x==='Shortest observed price'?6:x==='Context rank 1'?4:x==='Context rank 2'?2:1),0);}
function runnersMatch(e,a){const ids=new Set(a.map(x=>String(x.horse_id)));return e.choices.length===ids.size&&e.choices.every(c=>ids.has(c.id));}
// A delayed/partial feed cannot overwrite a more recent reference price.
function preserveQuotes(next,previous,now){
 const old=new Map(previous.map(r=>[r.id,r]));
 return next.map(r=>{
  const prior=old.get(r.id);
  if(!prior||prior.seen===null||(r.seen!==null&&r.seen>prior.seen))return r;
  const byId=new Map(prior.runners.map(h=>[h.id,h.odds]));
  const priceFor=h=>({...h,odds:byId.get(h.id)??null});
  return {...r,seen:prior.seen,quoteSource:prior.quoteSource,stale:now-prior.seen>=1800000,runners:r.runners.map(priceFor),highlighted:r.highlighted.map(priceFor)};
 });
}
function mount(){
 const doc=root.document;if(!doc?.getElementById('race-watch-list'))return;
 const el=(tag,txt,cls)=>{const e=doc.createElement(tag);if(txt)e.textContent=txt;if(cls)e.className=cls;return e;};
 const $=id=>doc.getElementById(id),when=root.DailyPaper.local,docs={};let mode='win',busy=false,flags=[],open=new Set(),records=[];
 const api={normalize:root.ResearchEngine.normalizeFeeds,eligible:root.CommunityEvidence.eligible,availability:root.ValueWatchEvidenceV3.selectionAvailability,community:root.ValueWatchEvidenceV3.communityEvidence,evaluate:root.ValueWatchEvidenceV3.evaluate};
 const price=n=>n==null?'No observed quote':Number(n).toLocaleString('en-GB',{minimumFractionDigits:2,maximumFractionDigits:3,useGrouping:false});
 function a(href,txt){const x=el('a',txt);x.href=href;x.target='_blank';x.rel='noopener noreferrer';return x;}
 function render(){
  const day=$('day').value||when(Date.now()).slice(0,10),items=records.filter(r=>when(r.off).slice(0,10)===day).sort((a,b)=>Number(a.started)-Number(b.started)||a.off-b.off),dst=$('race-watch-list');
  $('watch-market-note').textContent=mode==='win'?'Research only. Shortlist shows up to two runners per race. No verified edge or automatic entries.':'Top-two is a separate market. Value Watch does not currently supply verified top-two odds or probabilities. Win data is not a substitute.';
  const suffix=flags.length?' · some sources unavailable; last loaded data kept':'';
  $('race-health').textContent=items.length?items.length+' published UK racecards for this day'+suffix:busy?'Loading Value Watch racecards…':(Object.keys(docs).length?'No UK racecards found for this date in the published sources.':'Race data unavailable. Your paper ledger is unchanged.');
  dst.replaceChildren();
  for(const r of items){
   const d=el('details',null,'race-list-item');d.open=open.has(r.id);d.ontoggle=()=>{if(d.open)open.add(r.id);else open.delete(r.id);};
   const s=el('summary'),time=el('time',when(r.off).slice(11));time.dateTime=new Date(r.off).toISOString();
   const event=el('span',null,'race-meta'),sig=el('span',null,'race-signal');event.append(el('b',r.course),el('small',r.name));
   const top=r.highlighted.slice(0,2);
   const priceDetails=(h)=>{
    const q=el('span',null,'race-note runner-quote');
    q.append(el('b',price(h.odds)));
    if(h.odds!==null&&r.seen!==null){
     const sub=el('small',(r.stale||r.started?'Last observed · ':'Observed · ')+'Sky Bet · ');
     const t=el('time',when(r.seen).replace('T',' ')+' UK');t.dateTime=new Date(r.seen).toISOString();
     sub.append(t);if(r.quoteSource){sub.append(' · ',a(r.quoteSource,'Source'));}q.append(sub);
    }
    return q;
   };
   if(mode==='win'&&top.length){
    for(const h of top){const lead=el('span',null,'leader');lead.append(el('b',h.name),el('small',h.labels[0]));if(h.odds!==null&&r.seen!==null)lead.append(el('small',price(h.odds)+' · Sky Bet · '+(r.stale?'Last observed ':'Observed ')+when(r.seen).replace('T',' ')+' UK'));sig.append(lead);}
   }else sig.append(el('span',mode==='top2'?'Top two · not assessed':r.started?'Started · reference only':r.cutoff?'Inside five-minute cutoff':r.runners.length?'No current research highlights':'Runner list unavailable'));
   s.append(time,event,sig);
   const body=el('div',null,'race-body');
   if(r.source)body.append(a(r.source,'Source racecard'));
   if(mode==='top2')body.append(el('p','No verified Top 2 Finish prices or estimates in this feed. The declared field is shown for context.','race-note'));
   else if(r.seen!==null)body.append(el('p','Sky Bet reference prices only. Observation times are not bookmaker quote-change times.','race-note'));
   if(r.runners.length){const v=el('ul',null,'runner-list');for(const run of r.runners){const li=el('li');li.append(el('span',run.name),el('span',mode==='win'?run.labels.join(' · '):'','race-note runner-tags'),mode==='win'?priceDetails(run):el('span','Top two not assessed','race-note runner-quote'));v.append(li);}body.append(v);}
   else body.append(el('p','No current declaration list in this source.','race-note'));
   if(r.withdrawn.length)body.append(el('p','Non-runners / withdrawals: '+r.withdrawn.join(', '),'race-note'));
   d.append(s,body);dst.append(d);
  }
 }
 async function refresh(){
  if(busy)return;busy=true;$('refresh-races').disabled=true;
  const outcomes=await Promise.allSettled(specs.map(async ([kind,path])=>{const r=await fetch('../'+path,{cache:'no-cache'});if(!r.ok)throw Error();const d=await r.json();if(kind==='community'?d.schema_version!==1||!Array.isArray(d.entries):!safe(d)||!Number.isFinite(Date.parse(d.generated_at_utc))||Date.parse(d.generated_at_utc)>Date.now())throw Error();return [kind,d];}));
  flags=[];for(let i=0;i<outcomes.length;i++){const x=outcomes[i];if(x.status==='fulfilled'){const [kind,d]=x.value,prev=Date.parse(docs[kind]?.generated_at_utc),n=Date.parse(d.generated_at_utc);if(!Number.isFinite(prev)||!Number.isFinite(n)||n>=prev)docs[kind]=d;}else flags.push(specs[i][0]);}
  try{const now=Date.now();records=preserveQuotes(makeWatch(docs,api,now),records,now);}catch{flags.push('normalisation');}
  busy=false;$('refresh-races').disabled=false;render();
 }
 $('day').addEventListener('change',render);$('refresh-races').addEventListener('click',refresh);
 for(const b of doc.querySelectorAll('[data-watch-market]'))b.addEventListener('click',()=>{mode=b.dataset.watchMarket;for(const t of doc.querySelectorAll('[data-watch-market]'))t.setAttribute('aria-pressed',String(t===b));render();});
 setInterval(()=>{if(!doc.hidden)refresh();},300000);refresh();
}
if(rootBrowser())globalThis.addEventListener('DOMContentLoaded',mount);
function rootBrowser(){return typeof document!=='undefined';}
return {makeWatch,specs,contextLeads,preserveQuotes};
});
