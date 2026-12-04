(function(root,factory){
 const api=factory();
 if(typeof module==='object'&&module.exports)module.exports=api;
 else root.ValueWatchPriceStatus=api;
})(typeof globalThis!=='undefined'?globalThis:this,function(){
 'use strict';
 const MAX_AGE=30*60000;
 function classify(entry,now=Date.now()){
  if(!entry||!['observed','checked','expires','startMs'].every(key=>Number.isSafeInteger(entry[key]))||
     entry.observed>entry.checked||entry.checked>now||entry.expires<=entry.observed||entry.checked>=entry.expires||
     entry.expires!==Math.min(entry.startMs,entry.observed+MAX_AGE))return 'none';
  return now>=entry.expires?'expired':'fresh';
 }
 function racing(choices,startMs,now=Date.now()){
  const rows=(choices||[]).map(row=>row.quote).filter(q=>q&&['SOURCE_OBSERVED_UNVERIFIED','STALE_SOURCE_OBSERVATION'].includes(q.status)&&
   Number.isFinite(q.decimal)&&q.decimal>1&&q.bookmaker&&q.source&&Number.isFinite(Date.parse(q.observedAt)));
  if(!rows.length)return null;
  const [first]=rows,observed=Date.parse(first.observedAt);
  if(observed>now||observed>=startMs||!rows.every(q=>q.bookmaker===first.bookmaker&&q.source===first.source&&Date.parse(q.observedAt)===observed))return null;
  const expires=Math.min(startMs,observed+MAX_AGE);
  if(now<expires&&rows.some(q=>q.status==='STALE_SOURCE_OBSERVATION'))return null;
  return {state:now>=expires?'expired':'fresh',observed,expires,bookmaker:first.bookmaker,source:first.source};
 }
 const london=new Intl.DateTimeFormat('en-GB',{timeZone:'Europe/London',day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'});
 const when=ms=>london.format(ms)+' UK';
 function label(entry,state){
  if(state==='fresh')return 'Fresh snapshot · '+entry.bookmaker+' · observed '+when(entry.observed)+' · expires '+when(entry.expires)+' · not verified live';
  if(state==='expired')return 'Expired snapshot · '+entry.bookmaker+' · observed '+when(entry.observed)+' · expired '+when(entry.expires)+' · no current price shown';
  return 'No quote · no recent bookmaker price matched';
 }
 return {classify,racing,label};
});
