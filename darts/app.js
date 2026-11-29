'use strict';
(()=>{
 const Model=window.ValueWatchDarts, Evidence=window.ResearchFixtureEvidence, $=id=>document.getElementById(id);
 const feed='./feed.json', allowedKeys=new Set(['results','fixtures']);
 let local=null;
 const coverage=(confirmed,tentative,history,status)=>{
  $('coverage-confirmed').textContent=confirmed;
  $('coverage-tentative').textContent=tentative;
  $('coverage-history').textContent=history;
  $('coverage-verification').textContent=status;
 };

 const element=(parent,tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=String(text);if(cls)n.className=cls;parent.append(n);return n};
 function clear(){ $('matches').replaceChildren();$('fixtures-count').textContent='0';$('historic-count').textContent='0';$('forecast-count').textContent='0'; }
 function display(report,kind,tentative=[]){
  clear();
  $('historic-count').textContent=String(report.training_matches);
  $('fixtures-count').textContent=String(report.fixtures.length+tentative.length);
  const eligible=report.fixtures.filter(x=>x.status==='EXPERIMENTAL_UNCALIBRATED');
  $('forecast-count').textContent=String(eligible.length);
  $('feed-status').textContent=kind+' · '+eligible.length+' experimental forecasts / '+report.fixtures.length+' confirmed-time fixtures / '+tentative.length+' unconfirmed-date fixtures · UNVALIDATED / BLOCKED. '+(kind.startsWith('Local')?'Uploaded values are not independently authenticated.':'Published source receipts are required.');
  if(!report.fixtures.length&&!tentative.length){element($('matches'),'p','No source-confirmed or date-only upcoming darts fixtures currently available. No predictions are invented.');return}
  for(const f of tentative){
   const card=element($('matches'),'article',undefined,'match');
   element(card,'small',f.competition+' · '+f.date_utc+' UTC · start time unconfirmed');
   element(card,'h3',f.player_a.name+' vs '+f.player_b.name);
   element(card,'p','TIME UNCONFIRMED · Research calendar only. No valid pre-match probability or bookmaker odds.');
  }
  for(const f of report.fixtures){
   const card=element($('matches'),'article',undefined,'match');
   element(card,'small',f.competition+' · '+new Date(f.start_utc).toLocaleString('en-GB',{timeZone:'Europe/London',dateStyle:'medium',timeStyle:'short'})+' UK');
   element(card,'h3',f.player_a.name+' vs '+f.player_b.name);
   if(f.prob_a===null){
    element(card,'p',f.player_a.name+' has '+f.prior_a+' earlier matches and '+f.player_b.name+' has '+f.prior_b+'. D1 requires at least '+Model.MIN_MATCHES+' per player.');
    continue;
   }
   element(card,'strong',f.player_a.name+' '+(100*f.prob_a).toFixed(1)+'% · '+f.player_b.name+' '+(100*f.prob_b).toFixed(1)+'%');
   const meter=element(card,'div',undefined,'meter'),fill=element(meter,'div',undefined,'fill');fill.style.width=(100*f.prob_a)+'%';
   element(card,'small','Elo: '+f.rating_a.toFixed(1)+' vs '+f.rating_b.toFixed(1)+' · previous matches '+f.prior_a+'/'+f.prior_b+' · NOT CALIBRATED');
  }
 }
 function loadDocument(doc,kind,analysis=null){
  if(!doc||typeof doc!=='object'||Array.isArray(doc)||Object.keys(doc).some(k=>!allowedKeys.has(k)&&!['schema_version','research_only','model_validation','publication_gate','source_verification','generated_at_utc','source_receipts','coverage','tentative_fixtures'].includes(k)))throw Error('Unexpected data schema');
  if(kind==='Published feed'){
   if(doc.schema_version!==1||doc.research_only!==true||doc.model_validation!=='UNVALIDATED'||doc.publication_gate!=='BLOCKED')throw Error('Published research-only feed safeguards missing');
   if(doc.source_verification==='NOT_CONFIGURED'){
    if(doc.results.length||doc.fixtures.length||(doc.tentative_fixtures||[]).length)throw Error('Unconfigured source cannot publish results');
   }else if(doc.source_verification==='PROVIDER_OBSERVED_UNCORROBORATED'){
    const receipts=doc.source_receipts;
    if(!Array.isArray(receipts)||receipts.length!==4||!receipts.every(x=>x&&['results','fixtures'].includes(x.endpoint)&&/^[a-f0-9]{64}$/.test(x.sha256))||doc.coverage?.sample_only!==true)throw Error('Provider source receipts incomplete');
    if(doc.results.length>80||doc.fixtures.length>100||!Array.isArray(doc.tentative_fixtures)||doc.tentative_fixtures.length>100)throw Error('Bounded public display exceeded');
    const observed=Date.parse(doc.generated_at_utc);
    if(!Number.isFinite(observed)||observed>Date.now()+300000||Date.now()-observed>172800000)throw Error('Provider research snapshot stale or invalid');
   }else throw Error('Unknown provider verification status');
  }
  if(!Array.isArray(doc.results)||!Array.isArray(doc.fixtures))throw Error('Expected results and fixtures arrays');
  const at=new Date().toISOString().replace(/\.\d{3}Z$/,'Z');
  const upcoming=kind==='Published feed'?doc.fixtures.filter(f=>Date.parse(f.start_utc)>Date.now()+300000):doc.fixtures;
  const tentative=kind==='Published feed'&&Array.isArray(doc.tentative_fixtures)?doc.tentative_fixtures.filter(f=>f&&f.status==='DATE_ONLY_UNCONFIRMED'&&/^\d{4}-\d{2}-\d{2}$/.test(f.date_utc)&&f.date_utc>=new Date().toISOString().slice(0,10)&&f.player_a?.name&&f.player_b?.name&&f.competition):[];
  if(kind==='Published feed'){
   if(doc.source_verification==='NOT_CONFIGURED')coverage('0','0','0','No verified source feed configured. No independent fixture or result verification. UNVALIDATED / BLOCKED.');
   else coverage(String(upcoming.length),String(tentative.length),String(doc.results.length),'Provider-observed sample · NOT independently verified · UNVALIDATED / BLOCKED.');
  }else coverage('—','—','—','Local illustrative experiment: published provider counts not displayed. No independent verification.');
  const r=Model.model(doc.results,upcoming,at);
  let usingAggregate=false;
  if(kind==='Published feed' && doc.source_verification==='PROVIDER_OBSERVED_UNCORROBORATED' &&
     Evidence?.validAnalysis(analysis,Date.parse(at))){
   r.fixtures=r.fixtures.map(fixture=>{
    const result=Evidence.matchingDartsAnalysis(analysis,fixture);
    if(result)usingAggregate=true;
    return result||fixture;
   });
   if(usingAggregate)r.training_matches=analysis.training_matches;
  }
  const label=usingAggregate?'D1 · complete-day provider history':
   kind==='Published feed'&&doc.source_verification==='PROVIDER_OBSERVED_UNCORROBORATED'?'Provider-observed sample':kind;
  display(r,label,tentative);
 }
 async function refresh(){
  if(local)return;
  try{
   const version='?v='+Date.now(), options={cache:'no-store'};
   const [response,analysis]=await Promise.all([
    fetch(feed+version,options),
    fetch('./analysis.json'+version,options).then(r=>r.ok?r.json():null).catch(()=>null)
   ]);
   if(!response.ok)throw Error('Research feed unavailable');
   const doc=await response.json();
   if(!local)loadDocument(doc,'Published feed',analysis);
  }catch(error){clear();coverage('—','—','—','Published feed unavailable or invalid · no verified research counts. UNVALIDATED / BLOCKED.');$('feed-status').textContent='Darts research feed unavailable ('+(error?.message||'unknown error')+'). No predictions displayed.'}
 }
 $('refresh').addEventListener('click',()=>{local=null;$('import-json').value='';$('import-status').textContent='Local experiment cleared; loading the published feed.';refresh()});
 $('reset').addEventListener('click',()=>{local=null;$('import-json').value='';$('import-status').textContent='Local experiment cleared.';refresh()});
 $('import-json').addEventListener('change',async()=>{
  const file=$('import-json').files?.[0];if(!file)return;
  if(file.size>3000000){$('import-status').textContent='File exceeds the 3MB local-import limit.';return}
  try{
   const doc=JSON.parse(await file.text());
   // Validate before replacing an active local experiment.
   const now=new Date().toISOString().replace(/\.\d{3}Z$/,'Z');
   Model.model(doc.results,doc.fixtures,now);
   local=doc;loadDocument(doc,'Local illustrative research');
   $('import-status').textContent='Local JSON processed in this browser only. No source verification, market odds or betting recommendation.';
  }catch(error){$('import-status').textContent='Import rejected: '+(error?.message||'Invalid JSON')+'. Previous published data remain unchanged.'}
 });
 refresh();
})();
