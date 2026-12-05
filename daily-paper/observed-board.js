(function(root){
'use strict';
const local=new Intl.DateTimeFormat('sv-SE',{timeZone:'Europe/London',year:'numeric',month:'2-digit',day:'2-digit'});
const day=ms=>local.format(new Date(ms));
const stamp=ms=>new Intl.DateTimeFormat('en-GB',{timeZone:'Europe/London',day:'numeric',month:'short',year:'numeric',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).format(new Date(ms))+' UK';
const decimal=n=>Number(n).toLocaleString('en-GB',{minimumFractionDigits:2,maximumFractionDigits:3,useGrouping:false});
const validURL=v=>{try{const u=new URL(v);return u.protocol==='https:'&&!u.username&&!u.password?u.href:'';}catch{return '';}};
function validate(d,now){
 if(d?.schema!==1||d.kind!=='PRE_EVENT_RACING_REFERENCE'||!Array.isArray(d.races)||d.races.length>400)return [];
 return d.races.filter(r=>typeof r.id==='string'&&Number.isFinite(r.off)&&typeof r.course==='string'&&typeof r.name==='string'&&Array.isArray(r.field)&&r.field.length<=60&&Array.isArray(r.highlights)&&r.highlights.length<=2).map(r=>{
  const field=r.field.filter(h=>typeof h.id==='string'&&typeof h.name==='string');
  const highlights=r.highlights.filter(h=>typeof h.id==='string'&&typeof h.name==='string'&&Array.isArray(h.labels)&&h.labels.every(l=>typeof l==='string')&&Number.isFinite(h.shownAt)&&h.shownAt<=now&&h.shownAt<r.off-300000);
  const quotes={};for(const h of [...field,...highlights]){
   const q=r.quotes?.[h.id];if(q?.book==='Sky Bet'&&Number.isFinite(q.odds)&&q.odds>1&&q.odds<=1001&&Number.isFinite(q.seen)&&q.seen<r.off&&q.seen<=now&&validURL(q.source))quotes[h.id]=q;
  }
  return {...r,field,highlights,quotes};
 });
}
const dir=root.document?.currentScript?.src;
let pending;
async function load(){
 if(!pending)pending=fetch(new URL('observed-racing.json',dir),{cache:'no-cache'}).then(r=>{if(!r.ok)throw Error();return r.json();}).then(d=>validate(d,Date.now())).catch(e=>{pending=undefined;throw e;});
 return pending;
}
function mount(){
 const host=root.document.getElementById('observed-racing-home');if(!host)return;
 const $=s=>host.querySelector(s),date=$('input'),outer=$('[data-observed-list]'),health=$('[data-observed-status]');
 const slot=$('[data-observed-saved]'),all=$('input[type=checkbox]');
 const el=(tag,str)=>{const n=document.createElement(tag);if(str)n.textContent=str;return n;};
 const link=(href,label)=>{const n=el('a',label);n.href=href;n.target='_blank';n.rel='noopener noreferrer';return n;};
 const getDay=delta=>{const t=day(Date.now());return new Date(Date.parse(t+'T12:00:00Z')+delta*86400000).toISOString().slice(0,10);};
 let data=null;
 function render(){
  outer.replaceChildren();slot.replaceChildren();
  try{
   const local=JSON.parse(localStorage.getItem('valueWatch.dailyPaper.v1')||'{}');
   const saved=Object.values(local.entries||{}).filter(e=>Number.isFinite(e?.start)&&day(e.start)===date.value);
   if(saved.length){
    slot.append(el('strong','Your saved £1 paper entries'));
    const list=el('ul');for(const q of saved){
     if(typeof q.event!=='string'||typeof q.runner!=='string')continue;
     const row=el('li',q.event+' · '+q.runner+' · '+decimal(q.odds)+' · Frozen paper price · '+q.book+' · '+(Number.isFinite(q.q??q.seen)?stamp(q.q??q.seen):'Time not recorded'));
     if(validURL(q.src))row.append(' · ',link(q.src,'Source'));list.append(row);
    }
    slot.append(list);
   }
  }catch{}
  if(data===null)return;
  const records=data.filter(r=>day(r.off)===date.value),relevant=records.filter(r=>r.highlights.length||Object.keys(r.quotes).length);
  health.textContent=records.length?relevant.length+' races with archived evidence; '+records.filter(r=>r.highlights.length).length+' with research highlights.':'No archived races for that date.';
  for(const r of relevant){
   if(!all.checked&&!r.highlights.length&&records.some(r=>r.highlights.length))continue;
   const row=el('article');row.className='observed-race';
   row.append(el('strong',stamp(r.off)+' · '+r.course),el('p',r.name));
   const runners=r.highlights.length?r.highlights:r.field.filter(h=>r.quotes[h.id]);
   if(!r.highlights.length)row.append(el('p','No research highlight recorded.'));
   const ul=el('ul');for(const h of runners){
    const q=r.quotes[h.id];const li=el('li');li.append(el('b',h.name));
    if(h.labels?.length)li.append(' · '+h.labels[0]);
    if(q)li.append(' · '+decimal(q.odds)+' · Last observed · '+q.book+' · '+stamp(q.seen)+' · ',link(q.source,'Source'));
    else li.append(' · No archived pre-event price');
    ul.append(li);
   }
   row.append(ul);outer.append(row);
  }
  if(!outer.children.length&&records.length)outer.append(el('p','No research highlights saved for this date. Tick “Include price-only races” to see the recorded prices.'));
 }
 for(const b of host.querySelectorAll('button[data-observed-day]'))b.onclick=()=>{date.value=getDay(Number(b.dataset.observedDay));render();};
 date.value=getDay(0);date.addEventListener('change',render);all.addEventListener('change',render);
 root.addEventListener('storage',e=>{if(e.key==='valueWatch.dailyPaper.v1')render();});
 load().then(rows=>{data=rows;render();}).catch(()=>{health.textContent='Archived racing prices are unavailable right now. Saved paper entries are still shown if you have any.';render();});
}
if(typeof module==='object'&&module.exports)module.exports={validate};
else{root.ValueWatchObserved={load,stamp,decimal};root.addEventListener('DOMContentLoaded',mount);}
})(globalThis);
