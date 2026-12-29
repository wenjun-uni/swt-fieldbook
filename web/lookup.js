// Local public facts and a separate worksheet for student-supplied values.
(function(){
 const $=k=>document.getElementById(k), norm=s=>(s||'').trim().toLowerCase().replace(/\s+/g,' ');
 const clean=k=>$(k).replaceChildren(),get=k=>$(k).value.trim();
 const node=(p,tag,str,cl)=>{const s=document.createElement(tag);s.textContent=str;if(cl)s.className=cl;p.append(s);return s};
 const link=(p,title,url)=>{const a=node(p,'a',title+' ↗');a.target='_blank';a.rel='noopener noreferrer';a.href=url};
 const amount=n=>Number.isFinite(n)?'$'+n.toLocaleString('en-US',{maximumFractionDigits:2}):'待核';
 const read=k=>get(k)&&$(k).validity.valid?$(k).valueAsNumber:null;
 const match=(q,v)=>!q||norm(q)===norm(v), pair=(tab,city)=>Object.entries(tab||{}).find(([k])=>norm(k)===norm(city))?.[1];
 const option=(el,content,value)=>el.append(new Option(content,value));
 const states=Object.keys(geo).sort();
 function initState(k,blank){const x=$(k);option(x,blank,'');for(const a of states)option(x,a+' · '+geo[a].zh,a)}
 initState('qState','全部州');initState('rState','请选择');
 $('dataHeading').textContent='公开资料 · '+offers.length+' 条岗位文件记录 / '+Object.values(acs.states).flat().length.toLocaleString('en-US')+' 个县及同级地区';
 const food=prices.food;
 for(const group of Object.keys(food.groups))option($('groupFood'),group+' 岁',group);
 $('groupFood').selectedIndex=1;
 for(let n=1;n<=7;n++)option($('houseFood'),n===7?'7 人及以上':n+' 人',n);
 const fact=(p,k,v)=>{const div=node(p,'div',k);node(div,'b',v)};
 let pageSize=5;
 function jobs(){
  const st=get('qState'),town=get('qCity'),company=norm(get('qEmployer')),job=norm(get('qRole'));
  const list=offers.filter(o=>(!$('hasHistory').checked||o.previousHours!=null)&&match(st,o.state)&&match(town,o.city)&&norm(o.employer).includes(company)&&norm(o.role+' '+o.year).includes(job)).sort((a,b)=>b.year-a.year||a.employer.localeCompare(b.employer));
  $('qCount').textContent=list.length+' 条匹配';
  $('qExplanation').textContent=list.length?'按名称匹配的候选岗位。核实雇主主体、具体门店和岗位后再参考。以下是招募条件，不能证明实际排班、在招状态或个人收入。':'没有匹配记录。请核对英文拼写、州和门店，或向 Sponsor 索要当季说明。没有记录也不能证明好坏。';
  const box=$('qJobs');clean('qJobs');
  for(const r of list.slice(0,pageSize)){
   const el=node(box,'div','','panel');
   node(el,'div',r.year+' · '+r.city+', '+r.state,'eyebrow');
   node(el,'h3',r.employer);node(el,'p',r.role,'fieldKey');
   const g=node(el,'div','','facts');
   fact(g,'资料时薪 · 美元',amount(r.rate));
   fact(g,'招募平均工时 / 周',r.hours==null?'未明确':r.hours+' h');
   fact(g,'住宿周费 · 美元',r.rent==null?'见条款':amount(r.rent));
   fact(g,'表内上年季节工周均',r.previousHours==null?'未提供':r.previousHours+' h');
   node(el,'p',r.hoursBasis+(r.hoursLow!=null&&r.hoursHigh!=null?'（'+r.hoursLow+'–'+r.hoursHigh+' h）':'')+'。'+r.rentBasis+(r.tips?'。小费另核，不计入基础收入。':''));
   if(r.previousHours!=null)node(el,'p','上年约 '+r.previousYear+' 年（推算）。'+r.previousBasis,'small');
   node(el,'p',r.notes,'today');
   node(el,'p',r.source+' · '+r.yearBasis+' · '+r.checked+' 查阅','small');
   link(el,'查看来源',r.url);node(el,'small',r.pages||'查原始说明');
  }
  if(list.length>pageSize){const b=node(box,'button','再看五条');b.onclick=()=>{pageSize+=5;jobs()}}
 }
 function refreshJobs(){pageSize=5;jobs()}
 function cities(){
  clean('qCities');const set=new Set(offers.filter(j=>match(get('qState'),j.state)).map(j=>j.city));
  for(const t of prices.routes)if(!get('qState')||t.states.includes(get('qState')))t.cities.forEach(c=>set.add(c));
  for(const c of [...set].sort())option($('qCities'),c,c);
 }
 function counties(hint){
  clean('rCounty');option($('rCounty'),'请确认居住县','');
  const st=get('rState');
  for(const [f,n] of acs.states[st]||[])option($('rCounty'),n,f);
  if(hint&&st===get('qState'))$('rCounty').value=pair(prices.countyHints[st],get('qCity'))||'';
  rent();
 }
 function rent(){
  clean('qRent');const p=$('qRent'),f=get('rCounty'),row=acs.states[get('rState')]?.find(r=>r[0]===f);
  if(row){
   node(p,'p',row[1]+' · '+acs.year+' · 月租中位数','fieldKey');
   for(const [i,label] of [[2,'全户型'],[4,'一卧室'],[6,'两卧室']])node(p,'p',label+'　'+(row[i]==null?'未公布':amount(row[i])+(row[i+1]==null?'（误差未提供）':' ± '+amount(row[i+1]))));
   node(p,'p','± 为 90% 置信水平的抽样误差，不是房价区间。居住县为建议或手选，跨县住宿请改选。','small');
  }else node(p,'p','选择宿舍所在的州、县，查看有数据的整户月租。未知时不按同名城镇推断。');
  node(p,'p','包含规定口径下的水电燃料等费用。长期整户统计无法替代暑期床位周租，不自动分摊。','small');
  link(p,acs.source,acs.url+(row?'?g=050XX00US'+f:''));
 }
 function transit(){
  const p=$('qBus');clean('qBus');
  const ds=read('daysRide'),legs=read('ridesDay');
  const rows=prices.routes.filter(j=>j.states.includes(get('qState'))&&j.cities.some(c=>norm(c)===norm(get('qCity'))));
  if(!rows.length)node(p,'p','未收录这一地点的本地票价。另查两端站名、班次、换乘和员工班车。');
  for(const r of rows){
   node(p,'p',r.agency,'fieldKey');
   node(p,'p',[['ride','单次'],['day','全天'],['month','月票']].filter(([k])=>r[k]!=null).map(([k,l])=>l+' '+amount(r[k])).join(' · '));
   if(ds!=null&&legs!=null&&!r.expires){
    const fare=legs===0?0:Math.min(r.day??Infinity,r.ride==null?Infinity:r.ride*legs);
    node(p,'b','按单次或日票较低价，约 '+amount(ds*fare)+' / 周');
   }else if(!r.expires)node(p,'p','填天数和付费乘车次数可比较单次票和日票。','small');
   node(p,'p',r.notes,'small');link(p,'运营方票价',r.url);
  }
  node(p,'p',prices.checked+' 查询。按乘车地点与实际日期核价。未计月票、额外接驳、夜班打车与折扣。','small');
 }
 function groceries(){
  clean('qFood');const p=$('qFood'),st=get('qState'),regional=food.regionalContext,ix=pair(regional[st],get('qCity')),extra=st==='AK'||st==='HI';
  if(ix!=null){
   node(p,'p',get('qCity')+' · '+regional.year+' 年食品杂货指数 '+ix,'fieldKey');
   node(p,'p',regional.source+'。只能提示物价差异，不能用来放大下面的个人预算。','small');link(p,'州劳工部门原表',regional.url);
  }
  if(extra){
   const a=st==='AK'?'Anchorage':'Hawaii';
   node(p,'p',a+' · '+food.period+' 四口参考家庭 '+amount(food.monthlyReferenceFamily[a])+' / 月。仅限原口径，不能除以 4 代替个人费用。');
   link(p,'USDA 地区附表',food.annex);
  }
  const factor=food.householdFactor[Number(get('houseFood'))-1],x=food.groups[get('groupFood')].map(v=>amount(Math.round(v*factor*100)/100));
  node(p,'p','美国本土 48 州及 DC 基准 · '+food.period+(extra?'（不适用本州报价）':''));
  node(p,'div',x.join(' / '),'bigVal');
  node(p,'p','美元 / 人 / 周，依次为原表女、男分组，已乘家庭人数系数 '+factor+'。全餐在家制作。按合伙买菜人数选择，非同住人数。两个数不代表最低和最高价。','small');
  link(p,'USDA 来源及调整系数',food.url);link(p,'月报目录',food.index);
 }
 const expenseKeys=['foodM','busM','otherM'];
 function total(){
  const a=expenseKeys.map(read),ok=a.every(Number.isFinite),sum=a.reduce((v,n)=>v+Math.round(100*n),0)/100;
  $('qSum').textContent=ok?'个人非房租周费 '+amount(sum):'请补齐三项，确实免费才填 0。';
  $('useCosts').disabled=!ok;
  $('useCosts').onclick=()=>{
   const x=$('d-cost');
   if(!ok||!confirm('这会将首页“每周餐饮、交通等”改为 '+amount(sum)+'。请核对是否为同一岗位，并确认未重复计费。'))return;
   x.value=sum;x.dispatchEvent(new Event('input'));location.hash='home';
  };
 }
 function changePlace(){
  for(const k of [...expenseKeys,'daysRide','ridesDay'])$(k).value='';
  $('rState').value=get('qState');counties(true);refreshJobs();groceries();transit();total();
 }
 function search(st,city,name=''){
  $('hasHistory').checked=false;$('qState').value=st;cities();$('qCity').value=city;$('qEmployer').value=name;$('qRole').value='';
  changePlace();
 }
 $('qState').onchange=()=>search(get('qState'),'');
 $('hasHistory').onchange=refreshJobs;$('qCity').oninput=changePlace;$('qEmployer').oninput=$('qRole').oninput=refreshJobs;
 $('rState').onchange=()=>counties(false);$('rCounty').onchange=rent;
 $('daysRide').oninput=$('ridesDay').oninput=transit;
 $('groupFood').onchange=$('houseFood').onchange=groceries;
 for(const k of expenseKeys)$(k).oninput=total;
 $('skipCost').onclick=()=>$('costHead').scrollIntoView();
 $('mdExample').onclick=()=>search('MD','Ocean City');$('akExample').onclick=()=>search('AK','Juneau');$('everywhere').onclick=()=>search('','');
 window.showPublicFacts=(st,town,employer)=>{search(st,town,employer);location.hash='lookup'};
 search('','');
})();
