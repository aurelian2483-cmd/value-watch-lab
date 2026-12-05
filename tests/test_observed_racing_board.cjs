const assert=require('node:assert/strict');
const W=require('../daily-paper/race-watch.js'),O=require('../daily-paper/observed-board.js');
const file=require('../daily-paper/observed-racing.json');
const now=Date.parse('2026-12-05T19:13:00Z'),off=Date.parse('2026-12-05T18:20:00Z');
const runner={id:'42',name:'Reference Horse',labels:['Experimental shortlist'],shownAt:off-600000};
const base={id:'sample|'+off,off,course:'Newcastle',name:'Sample race',field:[runner],highlights:[runner],quotes:{42:{odds:6,book:'Sky Bet',seen:off-900000,source:'https://example.com/race'}}};
const unpack=r=>O.validate({schema:1,kind:'PRE_EVENT_RACING_REFERENCE',races:[r]},now);
const a=W.mergeHistory([],unpack(base),now)[0];
assert.equal(a.started,true);assert.equal(a.highlighted[0].name,'Reference Horse');assert.equal(a.runners[0].quote.odds,6);
assert.equal(a.runners[0].quote.seen,off-900000);
const later={...base,quotes:{42:{...base.quotes[42],seen:off}}};
assert.equal(W.mergeHistory([],unpack(later),now)[0].runners[0].odds,null);
const current={...a,runners:[{...a.runners[0],quote:{...a.runners[0].quote,seen:off-200000,odds:5.5}}],highlighted:[]};
assert.equal(W.mergeHistory([current],unpack(base),now)[0].runners[0].odds,5.5);
const declaredId='952440|1796484420000',provisionalId='951943|1796484600000';
const chepstow=file.races.find(r=>r.id===declaredId);
// This archived pair eventually ages out of the rolling index.
if(chepstow){
 assert.deepEqual(chepstow.supersedes,[provisionalId]);
 assert(!file.races.some(r=>r.id===provisionalId));
 assert.equal(chepstow.quotes['1247483'].odds,6.5);
}
const provisional={...a,id:provisionalId,runners:[],highlighted:[]};
const declared={...base,id:declaredId,supersedes:[provisionalId]};
assert.deepEqual(W.mergeHistory([provisional],unpack(declared),now).map(r=>r.id),[declaredId]);
assert.equal(W.mergeHistory([{...provisional,highlighted:[runner]}],unpack(declared),now).length,2);
const data=O.validate(file,Date.now());
assert(data.length>0);
assert(data.some(r=>Object.values(r.quotes).some(q=>q.seen<r.off)));
assert(data.every(r=>Object.values(r.quotes).every(q=>q.book==='Sky Bet'&&q.seen<r.off)));
console.log('PASS: archived pre-event quotes, historical highlights, and no late quote backfill.');
