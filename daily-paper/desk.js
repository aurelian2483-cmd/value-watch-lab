'use strict';
const R=window.DailyPaper;
const $=id=>document.getElementById(id),day=$('day'),board=$('board'),football=$('football-board'),form=$('quote-form');
const money=n=>(n<0?'−':n>0?'+':'')+'£'+(Math.abs(n)/100).toFixed(2);
const cash=n=>'£'+(n/100).toFixed(2);
const price=n=>Number(n).toLocaleString('en-GB',{minimumFractionDigits:2,maximumFractionDigits:3,useGrouping:false});
function el(tag,txt,cls){const x=document.createElement(tag);if(txt)x.textContent=txt;if(cls)x.className=cls;return x;}
function link(h,txt){const a=el('a',txt);a.href=h;a.target='_blank';a.rel='noopener noreferrer';return a;}
const original={watch:{},entries:{}};let state=original,blocked=false;
try{const raw=localStorage.getItem(R.key);if(raw){state=JSON.parse(raw);if(!state||typeof state.watch!=='object'||typeof state.entries!=='object'||!state.watch||!state.entries)throw Error();}}catch{state=original;blocked=true;$('notice').textContent='Saved records could not be read. Changes are blocked to protect previous entries.';}
const opened=new Set();
function change(action,message){if(blocked)return;try{const s=structuredClone(state);action(s);localStorage.setItem(R.key,JSON.stringify(s));state=s;$('notice').textContent=message;render();}catch(e){$('notice').textContent=e.message||'Unable to save. Existing records kept.';}}
const stamp=(ms)=>R.local(ms).replace('T',' ')+' UK';
function resultForm(e){const f=el('form',null,'settle');const sel=el('select');sel.name='result';sel.setAttribute('aria-label','Result');for(const t of ['loss','win','void']){const o=el('option',t[0].toUpperCase()+t.slice(1));o.value=t;sel.append(o);}
 const src=el('input');src.type='url';src.name='source';src.placeholder='HTTPS result link';src.setAttribute('aria-label','Result source');src.required=true;
 const ret=el('input');ret.name='gross';ret.type='number';ret.step='0.01';ret.min='0.01';ret.placeholder='Gross return £';ret.setAttribute('aria-label','Verified gross return');ret.hidden=true;
 sel.onchange=()=>{ret.hidden=sel.value!=='win';ret.required=sel.value==='win';};
 f.append(sel,src,ret,el('button','Settle £1 paper entry'));
 f.onsubmit=ev=>{ev.preventDefault();change(s=>R.settle(s,e.id,sel.value,ret.value,src.value,Date.now()),'Paper result saved.');};
 return f;}
function render(){const now=Date.now(),date=day.value;const t=R.totals(Object.values(state.entries),date);
 $('net').textContent=!t.count?'No entries':!t.settled?(t.open?'Not settled':'All void'):money(t.net);
 $('settled').textContent=cash(t.settled);$('open').textContent=cash(t.open);$('outcomes').textContent=t.win+' / '+t.loss+' / '+t.void;
 board.replaceChildren();football.replaceChildren();const rows=Object.values(state.watch).filter(x=>R.local(x.latest.start).slice(0,10)===date).sort((a,b)=>a.latest.start-b.latest.start);
 $('empty').hidden=rows.some(w=>w.latest.sport==='racing');$('football-empty').hidden=rows.some(w=>w.latest.sport==='football');
 for(const w of rows){const q=w.latest,e=state.entries[q.id];const details=el('details',null,'entry');details.open=opened.has(q.id);details.ontoggle=()=>{if(details.open)opened.add(q.id);else opened.delete(q.id);};
  const sum=el('summary');const label=el('span');label.append(el('b',q.event),el('small',q.runner+' · '+R.local(q.start).slice(11)));const quote=el('span');quote.append(el('b',price(q.odds)),el('small',q.book+' · '+(q.q===null?'Observed ':'Quote ')+stamp(q.q??q.seen)));
  sum.append(label,quote,el('span',e?(e.result?e.result.type.toUpperCase():'£1 paper trial'):['Stale','Started'].includes(R.status(q,now))?'Last observed · '+R.status(q,now).toLowerCase():R.status(q,now),'state'));
  const body=el('div',null,'entry-body');const current=el('p',q.book+' · '+stamp(q.seen)+' checked · ');
  current.append(link(q.src,'Check market'));body.append(current,el('p',q.q===null?'Bookmaker quote time not verified.':'Bookmaker quote: '+stamp(q.q),'muted'));
  if(w.previous)body.append(el('p','Previous '+price(w.previous.odds)+' at '+stamp(w.previous.seen)+' → '+price(q.odds)+' last checked. Movement is not a pick.','muted'));
  if(e){body.append(el('p','Frozen paper price: '+price(e.odds)+' · '+stamp(e.seen)));if(e.result){const p=el('p',e.result.type.toUpperCase()+' · '+money(e.result.cents-100)+' · ');p.append(link(e.result.src,'Result source'));body.append(p);}else if(now>=e.start)body.append(resultForm(e));}
  else if(R.canRecord(q,now)){const b=el('button','Record £1 paper trial');b.onclick=()=>change(s=>R.record(s,q.id,Date.now()),'£1 paper entry recorded.');body.append(b);}
  details.append(sum,body);(q.sport==='football'?football:board).append(details);
 }
}
form.onsubmit=ev=>{ev.preventDefault();const input=Object.fromEntries(new FormData(form));change(s=>{const q=R.makeQuote(input,Date.now());R.addQuote(s,q);day.value=R.local(q.start).slice(0,10);},'Price saved. Original paper entries are unchanged.');};
for(const target of document.querySelectorAll('a[href="#capture"],a[href="#rules"]'))target.addEventListener('click',()=>{const d=document.querySelector(target.hash);if(d)d.open=true;});
for(const target of document.querySelectorAll('.mobile-menu a'))target.addEventListener('click',()=>{target.closest('details').open=false;});
day.onchange=render;day.value=R.local(Date.now()).slice(0,10);render();
setInterval(()=>{if(!document.hidden&&!board.contains(document.activeElement)&&!football.contains(document.activeElement))render();},60000);
