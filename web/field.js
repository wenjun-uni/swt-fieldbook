// Display only references, never copy them into an individual's plan implicitly.
const field = (()=>{
 const norm=s=>(s||'').toLowerCase().trim().replace(/\s+/g,' ');
 const money=n=>n==null?'待核':(n<0?'−':'')+'$'+Math.abs(n).toFixed(2);
 const key=x=>JSON.stringify([x.state,norm(x.city),x.season,norm(x.siteKey||x.employer),norm(x.roleKey||x.role)]);
 const groups=new Map();
 for(const r of offers){
  const k=key(r);
  if(!groups.has(k))groups.set(k,[]);
  groups.get(k).push(r);
 }
 for(const [k,rows] of groups){
  if(new Set(rows.map(x=>x.year)).size<2)groups.delete(k);
  else rows.sort((a,b)=>a.year-b.year);
 }
 const history=r=>groups.get(key(r))||[];
 function candidates(st,town){
  const place=s=>norm((s||'').replace(/[-‐‑–]/g,' '));
  const q=place(town);
  if(!q||!st)return [];
  const found=(acs.states[st]||[]).filter(([f])=>(places.counties[f]||'').split('|').some(name=>place(name)===q)).map(r=>r[0]);
  const known=Object.entries(prices.countyHints[st]||{}).find(([k])=>place(k)===q)?.[1];
  if(known&&!found.includes(known))found.push(known);
  return found;
 }
 const brand=s=>' '+norm(s).replace(/[^a-z0-9]+/g,' ').trim()+' ';
 const extras=(st,town,employer='')=>(prices.extras||[]).filter(r=>r.state===st&&norm(r.city)===norm(town)
   &&(r.employer?brand(employer).includes(brand(r.employer)):!['住宿','员工福利'].includes(r.category)));
 const terms=r=>r.year+' · '+money(r.rate)+'/h · '+(r.hours!=null?r.hours:r.hoursLow!=null&&r.hoursHigh!=null?r.hoursLow+'–'+r.hoursHigh:'待核')+' h/周 · 住宿 '+money(r.rent)+'/周';
 const localMeal=f=>{
  const a=countyCosts.cents[f];
  return a?countyCosts.years.map((y,i)=>y+' 年 '+money(a[i]/100)).join('　'):'';
 };
 const localRent=f=>Object.entries(countyCosts.alaska[f]||{}).map(([y,v])=>y+' 年　'+money(v[0])+' / '+money(v[1])+'　空置 '+v[3]+'%（调查 '+v[2]+' 户）');
 return {history,terms,candidates,extras,localMeal,localRent,key,norm,money,series:groups.size};
})();
