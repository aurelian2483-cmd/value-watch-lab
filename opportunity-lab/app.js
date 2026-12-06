'use strict';
(() => {
 const $=id=>document.getElementById(id);
 const type=$('arb-type'),outcomes=$('arb-outcomes');
 const templates={3:[['Home win',''],['Draw',''],['Away win','']],2:[['Side A wins',''],['Side B wins','']]};
 function outcomeFields(){
   outcomes.replaceChildren();
   templates[type.value].forEach((row,i)=>{
     const wrap=document.createElement('div');wrap.className='outcome-row';
     const label=document.createElement('label');label.textContent='Outcome';
     const name=document.createElement('input');name.type='text';name.maxLength=80;name.value=row[0];name.required=true;name.setAttribute('aria-label','Outcome '+(i+1));
     label.append(name);
     const priceLabel=document.createElement('label');priceLabel.textContent='Odds · decimal or fractional';
     const price=document.createElement('input');price.type='text';price.inputMode='decimal';price.placeholder='e.g. 2.80 or 9/5';price.required=true;price.setAttribute('aria-label','Odds for '+row[0]);
     priceLabel.append(price);
     const sourceLabel=document.createElement('label');sourceLabel.textContent='Source or bookmaker (manual)';
     const source=document.createElement('input');source.type='text';source.maxLength=80;source.placeholder='Optional label';source.setAttribute('aria-label','Source for '+row[0]);
     sourceLabel.append(source);
     wrap.append(label,priceLabel,sourceLabel);outcomes.append(wrap);
   });
 }
 function parseOdds(raw){
   const s=String(raw||'').trim().replace(/,/g,'.');
   if(/^\d+(?:\.\d+)?\s*\/\s*\d+(?:\.\d+)?$/.test(s)){
     const [a,b]=s.split('/').map(Number);if(b<=0)return NaN;return a/b+1;
   }
   return Number(s);
 }
 const pounds=n=>'£'+n.toFixed(2);
 const oddsText=n=>n.toFixed(3).replace(/0+$/,'').replace(/\.$/,'');
 function calculateArb(event){
   event.preventDefault();
   const total=Number($('arb-total').value);
   const entries=[...outcomes.querySelectorAll('.outcome-row')].map(row=>({
     name:row.querySelector('input[aria-label^="Outcome"]').value.trim(),
     odds:parseOdds(row.querySelector('input[aria-label^="Odds"]').value),
     source:row.querySelector('input[aria-label^="Source"]').value.trim()||'Not supplied'
   }));
   if(!Number.isFinite(total)||total<=0){$('arb-result').className='result bad';$('arb-result').textContent='Enter a total stake greater than £0.';return}
   if(entries.some(x=>!x.name||!Number.isFinite(x.odds)||x.odds<=1)){ $('arb-result').className='result bad';$('arb-result').textContent='Enter valid odds above 1.0 for every outcome. Fractional examples: 13/10 or 5/2.';return}
   const sum=entries.reduce((n,x)=>n+1/x.odds,0),returned=total/sum,profit=returned-total,roi=profit/total*100;
   const isArb=sum<1-1e-12;
   const result=$('arb-result');result.className='result '+(isArb?'good':'bad');
   const heading=document.createElement('p');heading.innerHTML=isArb?'<strong>The entered prices meet the theoretical arbitrage condition.</strong>':'<strong>No theoretical arbitrage at these entered prices.</strong>';
   result.replaceChildren(heading);
   const metrics=document.createElement('div');metrics.className='metric-grid';
   [[ 'Implied-probability sum',(sum*100).toFixed(2)+'%' ],['Equal gross return',pounds(returned)],['Theoretical net per outcome',(profit>=0?'+':'')+pounds(profit)]].forEach(([a,b])=>{const d=document.createElement('div');d.className='metric';const s=document.createElement('span');s.textContent=a;const strong=document.createElement('strong');strong.textContent=b;d.append(s,strong);metrics.append(d)});
   result.append(metrics);
   const wrap=document.createElement('div');wrap.className='table-wrap';
   const table=document.createElement('table');
   table.innerHTML='<thead><tr><th>Outcome</th><th>Entered odds</th><th>Source</th><th>Balanced stake</th><th>Gross return</th><th>Net result</th></tr></thead>';
   const body=document.createElement('tbody');
   entries.forEach(x=>{const stake=total*(1/x.odds)/sum;const row=document.createElement('tr');[x.name,oddsText(x.odds),x.source,pounds(stake),pounds(stake*x.odds),(stake*x.odds-total>=0?'+':'')+pounds(stake*x.odds-total)].forEach((value,i)=>{const cell=document.createElement('td');if(i===0){const strong=document.createElement('strong');strong.textContent=value;cell.append(strong)}else cell.textContent=value;row.append(cell)});body.append(row)});
   table.append(body);wrap.append(table);result.append(wrap);
   const note=document.createElement('p');note.style.marginTop='12px';note.textContent=isArb?'Mathematical only: the calculation assumes all outcomes are covered with matching market rules and that every listed stake is accepted in full. Fees, limits, voids, price changes and settlement differences can remove the profit.':'Balanced stakes equalise the gross return, but at least one risk remains and the equalised return is below total stake.';
   result.append(note);
 }
 function calculateEV(event){
   event.preventDefault();
   const odds=parseOdds($('ev-odds').value),p=Number($('ev-prob').value)/100,stake=Number($('ev-stake').value);
   const result=$('ev-result');
   if(!Number.isFinite(odds)||odds<=1||!Number.isFinite(p)||p<=0||p>=1||!Number.isFinite(stake)||stake<=0){result.className='result bad';result.textContent='Enter odds above 1.0, a probability between 0 and 100%, and a stake above £0.';return}
   const ev=p*odds-1,fair=1/p,breakEven=1/odds,expectedNet=stake*ev;
   result.className='result '+(ev>0?'good':'bad');
   const top=document.createElement('p');top.innerHTML=ev>0?'<strong>Positive EV on your entered probability.</strong>':'<strong>No positive EV on your entered probability.</strong>';
   result.replaceChildren(top);
   const metrics=document.createElement('div');metrics.className='metric-grid';
   [['Entered odds',oddsText(odds)],['Fair odds from entered probability',oddsText(fair)],['Break-even probability',(breakEven*100).toFixed(2)+'%'],['Calculated EV',(ev*100).toFixed(2)+'%'],['Expected net on illustrative stake',(expectedNet>=0?'+':'')+pounds(expectedNet)],['Stake used for illustration',pounds(stake)]].forEach(([a,b])=>{const d=document.createElement('div');d.className='metric';const s=document.createElement('span');s.textContent=a;const strong=document.createElement('strong');strong.textContent=b;d.append(s,strong);metrics.append(d)});
   result.append(metrics);
   const note=document.createElement('p');note.style.marginTop='12px';note.textContent='This result follows only from the probability you entered. It does not establish that the estimate is accurate, independent, or profitable over time, and the illustrative stake is not a recommendation.';
   result.append(note);
 }
 type.addEventListener('change',outcomeFields);
 $('arb-form').addEventListener('submit',calculateArb);
 $('ev-form').addEventListener('submit',calculateEV);
 outcomeFields();
})();