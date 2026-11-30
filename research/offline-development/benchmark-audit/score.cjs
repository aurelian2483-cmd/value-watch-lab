// Run on the already inspected cohort only. The Python runner supplies the pinned historical module.
'use strict';
const fs = require('node:fs');
const {baseline, metrics, evaluateSeason} = require(process.argv[2]);
const games = JSON.parse(fs.readFileSync(0, 'utf8'));
const clamp = value => Math.max(.15, Math.min(4, value));
const average = xs => xs.reduce((a,b) => a+b,0)/xs.length;
const probs = (h,a) => [0,1,2].map(i => Math.exp(-metrics(h,a,i).log_loss));
const firstTwelve = mu => {
  let term=Math.exp(-mu), sum=term;
  for(let k=1;k<=11;k++){term*=mu/k;sum+=term;}
  return sum;
};
const actual = evaluateSeason(games).rows;
let past=[], output=[], form=new Map();
for(let i=0;i<games.length;){
  let j=i+1;
  while(j<games.length && games[j].date===games[i].date)j++;
  const day=games.slice(i,j);
  for(const g of day){
    const base=baseline(past,g);
    if(!base)continue;
    const f=average(form.get(g.home))-average(form.get(g.away));
    const rawH=base[0]*Math.exp(.025*f),rawA=base[1]*Math.exp(-.025*f);
    const h=clamp(rawH),a=clamp(rawA);
    const p=probs(h,a);
    const y=g.hg>g.ag?0:g.hg===g.ag?1:2;
    const row=actual[output.length];
    const id=[g.date,g.home,g.away].join('|');
    if(id!==[row.date,row.home,row.away].join('|') || Math.abs(Math.log(p[y])+row.scores['raw:0.025'].log_loss)>1e-12)throw Error('Historical replay mismatch');
    // Standard four-cell Dixon–Coles low-score correction. Total mass is preserved.
    const rho=-.08;
    const c=rho*h*a*Math.exp(-h-a)/(firstTwelve(h)*firstTwelve(a));
    const dc=[p[0]+c,p[1]-2*c,p[2]+c];
    // In a bivariate Poisson with common shock, the shared count cancels in the margin.
    const shared=.1*Math.min(h,a);
    output.push({id,y,p,rates:[h,a],unclipped:probs(rawH,rawA),dc,bivariate:probs(h-shared,a-shared),clamped:h!==rawH||a!==rawA});
  }
  for(const g of day){
    for(const [team,delta] of [[g.home,g.hg-g.ag],[g.away,g.ag-g.hg]]){
      const recent=form.get(team)||[];
      recent.push(delta);
      form.set(team,recent.slice(-5));
    }
  }
  past.push(...day);
  i=j;
}
if(output.length!==actual.length)throw Error('Eligibility mismatch');
process.stdout.write(JSON.stringify(output));
