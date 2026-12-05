(function(root){
'use strict';
const key='valueWatch.dailyPaper.v1',minute=60000;
const formatter=new Intl.DateTimeFormat('en-GB',{timeZone:'Europe/London',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hourCycle:'h23'});
function local(ms){const p=Object.fromEntries(formatter.formatToParts(ms).map(x=>[x.type,x.value]));return p.year+'-'+p.month+'-'+p.day+'T'+p.hour+':'+p.minute;}
function toUTC(value){if(!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(value||''))return NaN;const t=Date.parse(value+'Z');const choices=[t,t-60*minute].filter(ms=>Number.isFinite(ms)&&local(ms)===value);return choices.length===1?choices[0]:NaN;}
const str=x=>typeof x==='string'?x.trim():'';
const norm=x=>str(x).normalize('NFKC').toLowerCase().replace(/[^a-z0-9]/g,'');
function url(v){try{const p=new URL(v);return p.protocol==='https:'&&!p.username&&!p.password?p.href:'';}catch{return '';}}
function error(message){throw new Error(message);}
function makeQuote(x,now){
 const sport=x.sport, event=str(x.event),runner=str(x.runner),book=str(x.book),start=toUTC(x.start),seen=now,q=x.quoteTime?toUTC(x.quoteTime):null,src=url(x.source),odds=Number(x.odds);
 if(!['racing','football'].includes(sport)||!event||event.length>96||!runner||runner.length>80||!book||book.length>60||!src||!Number.isFinite(start)||!Number.isFinite(seen))error('Add the event, start time, bookmaker and a valid HTTPS price source.');
 if(sport==='football'&&!['home','draw','away'].includes(norm(runner)))error('For football, enter Home, Draw or Away.');
 if(norm(book).includes('paddypower'))error('Paddy Power prices are excluded.');
 if(!Number.isFinite(odds)||odds<1.01||odds>1001||Math.abs(Math.round(odds*1000)/1000-odds)>1e-8)error('Enter decimal odds using up to three decimal places.');
 if(seen>=start||q!==null&&(!Number.isFinite(q)||q>seen||q>=start))error('Save a pre-event price. Quote time cannot be in the future or at/after the start.');
 const id=[sport,start,norm(event),norm(runner),norm(book)].join('|');
 return {id,event,runner,book,sport,start,seen,q,odds,src};
}
function status(quote,now){if(now>=quote.start)return 'Started';if(quote.q!==null&&now-quote.q>=30*minute||now-quote.seen>=30*minute)return 'Stale';if(norm(quote.book).includes('skybet')||quote.q===null)return 'Reference only';return 'Checked price';}
function canRecord(quote,now){return status(quote,now)==='Checked price'&&quote.q<=now&&quote.seen<=now&&now<quote.start-5*minute;}
function addQuote(state,q){const past=state.watch[q.id];if(past&&q.seen<=past.latest.seen)error('That snapshot is not newer.');if(past&&past.latest.q!==null&&q.q===null)error('A timestamped price needs a newer timestamped quote.');if(past&&past.latest.q!==null&&q.q!==null&&(q.q<past.latest.q||q.q===past.latest.q&&q.odds!==past.latest.odds))error('A different price needs a newer bookmaker timestamp.');state.watch[q.id]={latest:q,previous:past?.latest||null};}
function record(state,id,now){const q=state.watch[id]?.latest;if(!q||!canRecord(q,now))error('No verified recent quote, or the five-minute cutoff has passed.');if(Object.values(state.entries).some(e=>e.sport===q.sport&&e.start===q.start&&norm(e.event)===norm(q.event)&&norm(e.runner)===norm(q.runner)))error('That outcome is already recorded for this event.');state.entries[id]={...q,recorded:now,result:null};}
function settle(state,id,result,gross,source,now){
 const e=state.entries[id],src=url(source);if(!e||e.result||now<e.start||!src||!['win','loss','void'].includes(result))error('A started event, result and HTTPS result source are required.');
 const amount=Number(gross);if(result==='win'&&(!str(gross)||!Number.isFinite(amount)||amount<=0||amount>e.odds+.005||Math.abs(Math.round(amount*100)/100-amount)>1e-8))error('Enter the verified gross return, including any deduction. Leave the entry open if it is unknown.');
 const cents=result==='win'?Math.round(amount*100):result==='void'?100:0;
 e.result={type:result,cents,src,recorded:now};
}
function totals(entries,day){const t={count:0,net:0,settled:0,open:0,win:0,loss:0,void:0};for(const e of entries){if(local(e.start).slice(0,10)!==day)continue;t.count++;if(!e.result){t.open+=100;continue;}t[e.result.type]++;if(e.result.type!=='void'){t.settled+=100;t.net+=e.result.cents-100;}}return t;}
const api={key,local,toUTC,makeQuote,status,canRecord,addQuote,record,settle,totals};if(typeof module==='object'&&module.exports)module.exports=api;else root.DailyPaper=api;
})(globalThis);
