(function(){
 const $=id=>document.getElementById(id),goals={save:'攒钱',english:'练英语',life:'生活便利',risk:'控制风险'};
 const tri={unknown:'待确认',yes:'是',no:'否'};
 const fields={
  workLocation:[['state','工作州',{ '':'选择州或特区',...Object.fromEntries(Object.entries(geo).map(([a,g])=>[a,a+' · '+g.zh]))}],['place','城市或镇','text'],['role','岗位或职责 · 不填姓名','text'],['season','工作季 · 如 2027 夏','text'],['employer','雇主或门店 · 选填英文','text']],
  hoursD:[['rate','税前基础时薪 $'],['tip','小费口径',{unknown:'待核实',no:'无小费',extra:'另有小费，暂不计入',included:'报价含小费，待拆分'}],['basis','参考工时依据',{unknown:'待核实',expected:'书面预计',minimum:'书面最低',oral:'口头或自行假设'}],['weeks','总计费周数',52],['lower','低工时 / 周',168],['mid','参考工时 / 周',168],['upper','高工时 / 周',168]],
  costD:[['rent','每周个人房租'],['cost','每周餐饮、交通等'],['fee','前期不可退总额含机票'],['trip','另外的旅行费'],['pct','预扣假设 %',99.99],['target','希望全季净攒下'],['deposit','预付押金'],['returnAmt','预计退回押金'],['cash','付费前可用现金'],['bridge','首薪前生活费周数',52],['rentBridge','首薪前预付几周房租',52]],
  gatesD:[['commute','单程通勤分钟',1440],['limit','能接受的分钟上限',1440],['housing','全程床位已落实？',tri],['late','本人接受夜班？',tri],['closing','岗位有夜班？',tri],['transit','晚班有办法回来？',tri],['sponsor','Sponsor 已确认岗位？',tri],['talk','工作中英语对话',{unknown:'待确认',frequent:'频繁',rare:'很少'}]]
 };
 const all=Object.values(fields).flat(),inputs={};let goal='save',demo=true,changed=false,transferred=false,aviator=false,source=null,homeCounty=null;
 const sample={state:'MD',place:'Ocean City',role:'酒店洗衣房（虚构）',season:'2027 夏',rate:16,tip:'no',basis:'expected',weeks:10,lower:24,mid:32,upper:38,rent:140,cost:85,fee:1450,trip:300,pct:10,deposit:250,returnAmt:250,cash:2300,bridge:2,rentBridge:2,target:1000,housing:'yes',transit:'unknown',sponsor:'yes',talk:'rare',commute:25,limit:30};
 const node=(p,tag,s,cl)=>{const x=document.createElement(tag);x.textContent=s;if(cl)x.className=cl;p.append(x);return x};
 const link=(e,title,url)=>{const a=node(e,'a',title);a.href=url;if(url.startsWith('https:')){a.target='_blank';a.rel='noopener noreferrer'}};
 const amt=x=>x==null?'待核':(x<0?'−':'')+'$'+(Math.abs(x)/100).toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2});
 for(const [id,grp] of Object.entries(fields))for(const [key,label,type] of grp){
  const el=node($(id),'label',label),sel=typeof type==='object',x=inputs[key]=node(el,sel?'select':'input','');
  if(key==='employer')el.style.gridColumn='1/-1'; x.id='d-'+key;x.autocomplete='off';
  if(sel)for(const [v,t] of Object.entries(type))x.add(new Option(t,v));
  else if(type==='text'){x.maxLength=65;x.spellcheck=false}
  else {x.type='number';x.min=key==='weeks'?1:key==='rate'?0.01:0;x.max=type||10000000;x.step=['weeks','bridge','rentBridge','commute','limit'].includes(key)?1:0.01;x.placeholder='未知留空';x.inputMode='decimal'}
  x.oninput=()=>{changed=true;draw()};
 }
 const reset=(flag,initial=false)=>{
  if(!initial&&changed&&!confirm('切换将清空岗位表单，是否继续？'))return;
  transferred=false;aviator=false;source=null;homeCounty=null;demo=flag;changed=false;goal='save';
  for(const [k,x] of Object.entries(inputs))x.value=(demo?sample[k]:null)??(x.options?x.options[0].value:'');
  draw();
 };
 function loadAviator(){
  if(changed&&!confirm('将替换首页输入，载入招聘资料与演练假设。继续吗？'))return;
  reset(false,true);demo=true;aviator=true;goal='english';
  const data={state:'AK',place:'Juneau',late:'no',employer:'Aviator Suites - Juneau',role:'Front Desk Agent',season:'2027 夏',basis:'expected',rate:16,tip:'no',lower:28,mid:32,upper:36,weeks:15,fee:2500,pct:10,rent:140,cost:125,deposit:0,returnAmt:0,trip:0,bridge:2,rentBridge:0,target:0,cash:2500};
  for(const [k,v] of Object.entries(data))inputs[k].value=v;
  draw();location.hash='home';
 }
 $('aviator').onclick=loadAviator;
 window.tryListing=x=>{
   if(!confirm('将替换首页输入，演练 '+x.year+' 年公开材料。只带入地点、名称和可识别的报价。租金、保证工时、上年填报和个人费用不会带入。'))return;
   reset(false,true);source=x;demo=true;
   const data={state:x.state,place:x.city,employer:x.employer,role:x.role,season:x.year+' 夏',tip:x.tips===true?'extra':x.tips===false?'no':'unknown'};
   if(!x.alternate&&x.rate!=null)data.rate=x.rate;
   if(x.hours!=null){data.mid=x.hours;data.basis='expected'}
   for(const [k,v] of Object.entries(data))inputs[k].value=v;
   draw();location.hash='home';
 };
 window.receiveCounty=(state,place,employer,fips)=>{
  homeCounty=fips?{state,place,employer,fips}:null;
 };
 window.addEventListener('hashchange',()=>{if(location.hash==='#report')draw()});
 $('sampleD').onclick=()=>reset(true);$('newD').onclick=()=>reset(false);
 for(const [k,t] of Object.entries(goals)){const b=node($('goals'),'button',t);b.dataset.goal=k;b.onclick=()=>{goal=k;draw()}}
 function draw(){
  const d={goal},errors=[];
  for(const [k,label] of all){const x=inputs[k];if(!x.validity.valid)errors.push(label+' 超出范围或精度，请核对。');d[k]=x.type==='number'?(x.value===''?null:x.valueAsNumber):x.value.trim()}
  let hrs=[d.lower,d.mid,d.upper].filter(Number.isFinite);
  if(hrs.some((n,i)=>i&&n<hrs[i-1]))errors.push('每周工时应从低到高排列。');
  if(d.weeks!=null&&Math.max(d.bridge,d.rentBridge)>d.weeks)errors.push('首薪前付费次数超过工作周数，请核对或用详细精算。');
  if(d.deposit!=null&&d.returnAmt>d.deposit)errors.push('退还金额不能超过押金。');
  const mode=source?'公开公告演练 · '+source.year+' · 仅供比较':aviator?(changed?'演练已调整 · 以当前输入为准':'Juneau 演练 · 招聘资料 + 假设'):transferred?(demo?'Offer 虚构样例 · 请勿当作行情':'来自 Offer · 请逐项复核'):demo?(changed?'虚构样例 · 已调整':'虚构样例 · 请勿当作当地行情'):'自填条件 · 仅本页计算';
  $('badgeD').textContent=mode;$('newD').classList.toggle('on',!demo);$('sampleD').classList.toggle('on',demo);
  for(const b of $('goals').children){b.classList.toggle('on',b.dataset.goal===goal);b.setAttribute('aria-pressed',b.dataset.goal===goal)}
  const [spine,strips,nums,ins,local,qs]=['spineD','strips','numsD','insightsD','localD','questionsD'].map(id=>{const el=$(id);el.replaceChildren();return el});
  $('whereD').textContent=[goals[goal],d.state,d.place,d.role,d.season].filter(Boolean).join(' · ');
  const openFacts=()=>window.showPublicFacts(d.state,d.place,d.employer);
  $('lookupGo').onclick=openFacts;
  const norm=s=>s.toLowerCase().trim().replace(/\s+/g,' ');
  const n=offers.filter(o=>(!d.state||d.state===o.state)&&(!d.place||norm(d.place)===norm(o.city))&&norm(o.employer).includes(norm(d.employer))).length;
  const evidence=$('fastLook');evidence.replaceChildren();
  const fast=node(evidence,'button',n?'查 '+n+' 条候选岗位及当地费用 →':'无匹配公告 · 查看当地开销 →');fast.onclick=openFacts;
  node(evidence,'p','按工作州、城市和雇主名称筛选。未核实同店同岗前，请勿代入旧报价。','small');
  $('profileGo').disabled=$('sendProfile').disabled=!!errors.length;
  $('profileNote').textContent=errors.length?'请先修正首页输入。':'只带入选项与数字，未保存前刷新会丢失。';
  $('sendProfile').onclick=$('profileGo').onclick=()=>{
    const win=document.querySelector('[data-art="profile"] iframe').contentWindow;
    if(typeof win.loadOffer!=='function'){alert('复盘页尚未加载。请稍后重试。');return}
    if(!errors.length&&win.loadOffer(d,demo))location.hash='profile';
  };
  const region=geo[d.state];node(local,'h3',region?region.en+' · '+region.zh:'按实际工作地查证');
  if(region){
   node(local,'p',region.wageNote);
   const town=townChecks.find(([a,b])=>a.includes(d.state)&&b.some(n=>n.toLowerCase()===d.place.toLowerCase()));
   if(town)node(local,'p',town[2]);
   else node(local,'p','用工作地市县、具体门店和工作日期核对地方规定与交通。同州其他城市只能提供查证思路。');
   for(const [key,title] of Object.entries({wage:'工资表',tipped:'小费规则',labor:'州劳动部门',tax:'州税务',dmv:'车管',dol:'劳动目录',taxGuide:'税务目录',dmvSource:'车管目录'}))link(local,title+' ↗',region[key]);
   node(local,'p','入口整理于 '+region.checked+'，适用规则和班表需按实际日期联网核实。','small');
  }else node(local,'p','填州和城市后显示相应的官方入口。仅凭州名无法评估雇主、工资或交通。');
  link(local,'十地通勤核查 →','#towns');link(local,'核算末班车 →','#choose');
  const list=(title,arr,cl)=>{if(!arr.length)return;node(ins,'h3',title,cl);const ul=node(ins,'ul','');for(const t of arr)node(ul,'li',t)};
  for(const id of ['downD','reportGo','detailGo','printD','exportD'])$(id).disabled=!!errors.length;
  $('detailGo').disabled=!!errors.length||d.tip==='included';
  $('detailGo').onclick=()=>{
   const w=document.querySelector('[data-art="budget"] iframe').contentWindow;
   if(!w.loadScenario||!confirm('将清空双岗精算原输入，复制首页条件到 A。生活费合计、预扣与时薪请复核。确认后再填发薪及扣租方式。'))return;
   w.loadScenario(d,demo);location.hash='budget'
  };
  if(errors.length){$('fullReport').textContent='输入有误，返回首页核对后再生成。';$('headlineD').textContent='请先核对输入';list('暂缓计算',errors,'alertD');return}
  const r=assess(d);
  $('headlineD').textContent=r.title;
  const focus={save:r.opportunities.find(x=>x.includes('目标'))||'先核对保证工时和总费用，再看结余是否达标。',english:r.opportunities.find(x=>/岗位交流|与顾客/.test(x))||'需要知道工作中谁和你说英语、每班多久。',life:r.opportunities.find(x=>x.includes('通勤约'))||'先核实晚班、采购和休息日能否出行。',risk:r.blocks.find(x=>/亏损|首薪/.test(x))||'先核实低工时、押金和开工延迟的影响。'}[goal];
  node(spine,'p',focus);
  if(source)node(spine,'p','公开材料演练。原件所列租金与工时口径需自行核对，换为本人方案时请点「填写我的岗位」。');
  if(aviator&&!changed)node(spine,'p','2027 招聘材料列 $16/h、平均 32 h 和预计周租 $140。其余为假设，包括首薪前仅预付两周生活费、房租全从工资扣。不能据此判断仍有空缺。');
  if(r.scenarios.length){
   node(spine,'p','每周税前 → 全季结余（按预扣假设）');
   for(const a of r.scenarios){const row=node(strips,'div','');node(row,'span',a.label+' '+a.hours+'h');node(row,'b',amt(a.gross)+' → '+amt(a.net),a.net<0?'negative':'')}
  }else node(strips,'p','填基础时薪和至少一档工时可算每周税前。含小费的合并价需先拆开。');
  const ln=t=>node(nums,'div',t);
  if(r.targetH!=null)ln((!d.target?'收支平衡':'达到 '+amt(Math.round(d.target*100))+' 目标')+'需每周约 '+r.targetH.toFixed(2)+' 小时。');
  if(r.maximumRent!=null)ln(r.maximumRent<0?'按参考工时，即使免租也达不到目标。':'按参考工时，达标周租上限为 '+amt(r.maximumRent)+'。');
  if(r.reserve!=null)ln('首薪前需备 '+amt(r.reserve)+'，含前期费用、押金、生活费 '+d.bridge+' 周和预付房租 '+d.rentBridge+' 周。');
  if(r.gap!=null)ln('首薪前资金缺口 '+amt(r.gap)+'，只计上述前期和周费。');
  if(r.shock!=null){ln('少一个有薪周且押金不退，参考结余变为 '+amt(r.shock)+'。');ln('每周增减 1 小时，全季约相差 '+amt(r.impact)+'。')}
  list('先解决',r.blocks,'alertD');list('针对你的目标',r.opportunities.filter(x=>x!==focus));list('还缺哪些依据',r.unknown);
  if(!ins.children.length)node(ins,'p','按输入未发现上述冲突。请继续核对工作期、Sponsor 书面文件与门店排班。');
  link(ins,'查看分析口径和限制 →','#decision');
  for(const t of [...new Set(r.questions)])node(qs,'p',t);
  if(homeCounty&&d.state===homeCounty.state&&norm(d.place)===norm(homeCounty.place)&&norm(d.employer)===norm(homeCounty.employer))d.homeCounty=homeCounty.fips;
  const doc=()=>summerReport(d,r,mode,goals[goal],all.map(([k,label])=>label.split(' · ')[0]+'　'+(inputs[k].options?inputs[k].selectedOptions[0].text:d[k]??'待核实')));
  if(location.hash==='#report')showReport(doc());
  $('reportGo').onclick=()=>showReport(doc());
  $('printD').onclick=()=>window.print();
  $('downD').onclick=$('exportD').onclick=()=>{
   const report=doc().text;
   const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([report],{type:'text/plain;charset=utf-8'}));a.download='swt-check.txt';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000);
  }
 }
 // Transfer only fields the student reviews in the embedded Offer panel.
 const frame=document.querySelector('[data-art="screen"] iframe');
 const connect=()=>{
  const doc=frame.contentDocument;
  if(!doc?.getElementById('tally')||doc.getElementById('useForPlan'))return;
  const box=node(doc.getElementById('tally').closest('section'),'div','');
  const btn=node(box,'button','核对后带入岗位判断','primary');btn.id='useForPlan';
  const note=node(box,'p','只带入原文里可识别且没有检测到矛盾的岗位、地点、时薪、工时、周租与押金。带入前请复核原件。其他数字留空。','hint');
  btn.onclick=()=>{
   const {data,isDemo}=frame.contentWindow.planTerms(),entries={};
   const add=(k,v)=>{if(v!==undefined&&v!==null&&v!=='')entries[k]=v};
   const parts=data.place?.split(/,\s*/);
   if(parts&&geo[parts[1].toUpperCase()]){add('place',parts[0]);add('state',parts[1].toUpperCase())}
   add('role',data.role);
   for(const [src,key] of [['wage','rate'],['rent','rent'],['deposit','deposit']])if(data[src])add(key,data[src].slice(1));
   const single=h=>h&&!h.includes('–')?parseFloat(h):null;
   const min=single(data.guaranteed),range=data.expected?.replace(/ h$/,'').split('–').map(Number);
   if(!(min!=null&&range&&min>range[0])){
    if(range){add('basis','expected');add('mid',range[0]);add('upper',range[1]);add('lower',min)}
    else if(min!=null){add('basis','minimum');add('mid',min)}
   }
   if(!Object.keys(entries).length){note.textContent='暂无可带入字段。请先核对格式和冲突的数字。';return}
   const lines=all.filter(([k])=>k in entries).map(([k,label,type])=>label+'　'+(type?.[entries[k]]&&typeof type==='object'?type[entries[k]]:entries[k]));
   if(!confirm((isDemo?'这是虚构演练。':'请与原件核对。')+'将替换首页全部输入。预计区间下端作为参考，上端作高档，单一书面保证可作低档。确认时薪不含小费、周租按个人计费后再继续。\n\n'+lines.join('\n')))return;
   const last=goal;reset(false,true);goal=last;demo=isDemo;transferred=true;
   for(const [k,v] of Object.entries(entries))inputs[k].value=v;
   changed=true;draw();location.hash='home';
  }
 };
 frame.addEventListener('load',connect);connect();
 $('toResults').onclick=()=>$('whereD').closest('.summaryD').scrollIntoView({block:'start'});
 $('toForm').onclick=()=>$('goals').scrollIntoView({block:'start'});
 if(location.hash==='#juneau')loadAviator();else reset(true,true);
})();
