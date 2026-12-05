'use strict';
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),{execFileSync}=require('node:child_process');
const root=path.resolve(__dirname,'..');
const E=require('../paper-lab/engine.js'),W=require('../daily-paper/race-watch.js');
const uk=new Intl.DateTimeFormat('sv-SE',{timeZone:'Europe/London',year:'numeric',month:'2-digit',day:'2-digit'});
const box={window:{},URL};box.globalThis=box.window;vm.createContext(box);
for(const n of ['evidence-v3','community-evidence'])vm.runInContext(fs.readFileSync(path.join(root,'paper-lab',n+'.js'),'utf8'),box);
const V=box.window.ValueWatchEvidenceV3,C=box.window.CommunityEvidence;
const api={normalize:E.normalizeFeeds,eligible:C.eligible,availability:V.selectionAvailability,community:V.communityEvidence,evaluate:V.evaluate};
const git=(...args)=>execFileSync('git',args,{cwd:root,encoding:'utf8',maxBuffer:32*1024*1024,stdio:['ignore','pipe','ignore']}).trim();
const read=(sha,file)=>{try{return JSON.parse(git('show',sha+':'+file));}catch{return null;}};
const now=process.argv[2]?Date.parse(process.argv[2]):Date.now();
if(!Number.isFinite(now))throw Error('Invalid date');
const dates=new Set([-2,-1,0,1,2].map(i=>uk.format(new Date(now+i*86400000))));
const rows=new Map();
const refs=git('log','--first-parent','-42','--format=%H','--','racing-research-data.json','racing-research/source-observations.json').split('\n').reverse();
for(const sha of refs){
 if(!/^[a-f\d]{40}$/.test(sha))continue;
 const at=Number(git('show','-s','--format=%ct',sha))*1000;
 if(at>now||at<now-4*86400000)continue;
 const docs={};for(const [kind,file] of W.specs)docs[kind]=read(sha,file);
 if(!docs.racing?.races?.length)continue;
 for(const r of W.makeWatch(docs,api,at)){
  if(!dates.has(uk.format(new Date(r.off))))continue;
  const saved=rows.get(r.id)||{id:r.id,off:r.off,name:r.name,course:r.course,source:r.source,field:[],highlights:[],quotes:{}};
  if(r.runners.length)saved.field=r.runners.map(({id,name})=>({id,name}));
  if(r.off>at+300000&&r.highlighted.length){
   saved.highlights=r.highlighted.slice(0,2).map(({id,name,labels})=>({id,name,labels,shownAt:at,commit:sha}));
  }
  if(r.seen!==null&&r.seen<r.off)for(const entry of r.runners){
   if(entry.odds>1&&(!saved.quotes[entry.id]||r.seen>saved.quotes[entry.id].seen)&&r.quoteSource)
    saved.quotes[entry.id]={odds:entry.odds,book:'Sky Bet',seen:r.seen,source:r.quoteSource,commit:sha};
  }
  rows.set(r.id,saved);
 }
}
// The append-only source market archive retains observations after the rolling feed drops them.
for(const r of rows.values()){
 const folder=path.join(root,'research/horse-market-archive',uk.format(new Date(r.off)),r.id.split('|')[0]);
 if(!fs.existsSync(folder))continue;
 for(const file of fs.readdirSync(folder).sort()){
  if(!/^[0-9a-f]{64}\.json$/.test(file))continue;
  const snap=JSON.parse(fs.readFileSync(path.join(folder,file),'utf8'));const seen=Date.parse(snap.observed_at_utc);
  if(snap.kind!=='HORSE_SOURCE_MARKET_CAPTURE'||snap.race_id!==r.id.split('|')[0]||Date.parse(snap.startUTC)!==r.off||snap.bookmaker!=='Sky Bet'||snap.executable_verified!==false||seen>=r.off||seen>now||!Number.isFinite(seen)||!/^https:\/\/www\.sportinglife\.com\//.test(snap.source)||snap.record_sha256!==file.slice(0,-5))continue;
  for(const q of snap.quotes||[])if(typeof q.horse_id==='string'&&typeof q.decimal==='number'&&q.decimal>1&&q.decimal<=1001&&(!r.quotes[q.horse_id]||seen>r.quotes[q.horse_id].seen))
   r.quotes[q.horse_id]={odds:q.decimal,book:'Sky Bet',seen,source:snap.source,receipt:'research/horse-market-archive/'+uk.format(new Date(r.off))+'/'+r.id.split('|')[0]+'/'+file};
 }
}
// Sporting Life used a provisional ID/time before declarations for this race.
// Keep both original source records in Git. Suppress the provisional card in the
// display index only when the declared card has evidence and the old card has none.
const provisional=rows.get('951943|1796484600000');
const declared=rows.get('952440|1796484420000');
if(provisional&&declared&&Object.keys(declared.quotes).length&&
   !provisional.highlights.length&&!Object.keys(provisional.quotes).length){
 declared.supersedes=[provisional.id];
 rows.delete(provisional.id);
}
const races=[...rows.values()].filter(r=>r.field.length||r.highlights.length).sort((a,b)=>a.off-b.off||a.id.localeCompare(b.id));
if(!races.length)throw Error('No source-backed racing records; existing index preserved.');
const dest=path.join(root,'daily-paper/observed-racing.json');
fs.writeFileSync(dest,JSON.stringify({schema:1,kind:'PRE_EVENT_RACING_REFERENCE',days:[...dates],races})+'\n');
for(const d of dates){const a=races.filter(r=>uk.format(new Date(r.off))===d);console.log(d,a.length,a.filter(r=>Object.keys(r.quotes).length).length,a.filter(r=>r.highlights.length).length);}
