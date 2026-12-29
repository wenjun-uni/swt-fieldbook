// One report model for the on-screen view, print / PDF and plain-text export.
function summerReport(d,r,mode,goal,inputs) {
 const {norm,money,terms}=field;
 const dollars=n=>n==null?'待核实':money(n/100);
 const status=k=>({yes:'已确认',no:'未满足',unknown:'待确认'})[d[k]]||'待确认';
 const location=[d.place,d.state].filter(Boolean).join(', ');
 const sameCity=x=>x.state===d.state&&norm(x.city)===norm(d.place);
 const city=offers.filter(sameCity);
 const matching=city.filter(x=>d.employer&&norm(x.employer).includes(norm(d.employer))&&d.role&&norm(x.role).includes(norm(d.role)));
 const qYear=d.season.match(/20\d\d/)?.[0];
 const byYear=matching.filter(x=>!qYear||x.year===Number(qYear));
 const item=byYear.length===1?byYear[0]:null;
 const archive=item?field.history(item):matching.length&&new Set(matching.map(field.key)).size===1?field.history(matching[0]):[];
 const record=item||archive[0];
 const ids=field.candidates(d.state,d.place);
 const county=d.homeCounty?Object.values(acs.states).flat().find(x=>x[0]===d.homeCounty):ids.length===1?acs.states[d.state].find(x=>x[0]===ids[0]):null;
 const f=county?.[0],menu=field.extras(d.state,d.place,d.employer).sort((a,b)=>['餐饮','日用'].includes(b.category)-['餐饮','日用'].includes(a.category));
 const lines=prices.routes.filter(t=>t.states.includes(d.state)&&t.cities.some(p=>norm(p)===norm(d.place)));
 const example=mode.includes('Juneau 演练');
 const hint=townChecks.find(([s,t])=>s.includes(d.state)&&t.some(a=>norm(a)===norm(d.place)))?.[2];
 const refs=[],sections=[];
 const cite=(label,url)=>{if(!url||refs.some(x=>x.url===url))return;refs.push({label,url})};
 for(const x of archive.length?archive:item?[item]:[]){
  cite(x.year+' · '+x.employer+' · '+x.pages+' · '+x.yearBasis,x.url);
  if(x.alternate)cite('另版 · '+x.alternate.pages,x.alternate.url);
 }
 if(county){
  cite(acs.source,acs.url+'?g=050XX00US'+f);
  cite(countyCosts.credit,countyCosts.source);
  cite('ODC-BY 1.0',countyCosts.license);
  if(countyCosts.alaska[f])cite('阿拉斯加州整户租金',countyCosts.alaskaSource);
 }
 for(const x of [...lines,...menu.slice(0,2)])cite(x.agency||x.source,x.url);
 if(geo[d.state])cite('工作州劳动部门 · 按当季复核',geo[d.state].labor);
 const add=(title,kind,...lines)=>sections.push({title,kind,lines:lines.flat().filter(Boolean)});
 const scenarios=r.scenarios.map(s=>s.label+' '+s.hours+' h／周　税前周薪 '+dollars(s.gross)+'　全季结余 '+dollars(s.net));
 const mid=r.scenarios.find(s=>s.key==='mid');
 const issues=[];
 if(item)for(const [k,j,t] of [['rate','rate','时薪'],['hours','mid','参考工时'],['rent','rent','周租']]){
   if(item[k]!=null&&d[j]!=null&&item[k]!==d[j])issues.push(t+'与候选公告不同，公告 '+item[k]+'，输入 '+d[j]+'。请核对年份和个别协议。');
 }
 add('判断与适用条件','个人判断',r.title+'。首要目标为'+goal+'。',r.blocks[0]||r.opportunities[0]||'先确认门店、排班与现金安排，再决定是否接受。',example?'本演练希望练英语且不接受夜班。在轮岗、培训和最晚下班时间明确前，暂缓决定。':'',mid?.net!=null?'参考情景净结余 '+dollars(mid.net)+'。还需查看低工时与首薪前周转。':'已知条件不足以判断整季结余。');
 add('Offer 条件与冲突','输入',mode, ['工作安排','工资与工时','预算与周转','个人限制与确认'].map((tag,i)=>{
       const values=inputs.slice([0,5,12,23][i],[5,12,23,inputs.length][i]).filter(s=>!s.endsWith('待核实')&&!s.endsWith('待确认')&&!s.endsWith('　'));
       return values.length?tag+'　'+values.join(' · '):'';
     }),
     example?'招聘材料列时薪 $16、平均每周 32 小时、周租 $140。其余数字均为演练假设，首薪前预留两周生活费，假设房租不预付。':'离线表格只核对输入。原件的岗位、单位、起止日期、最低工时和扣款条款需另行校验。',issues);
 add('雇主与历年记录',record?'公开材料':'待核实',
     item?item.employer+' · '+item.role+'（按名称匹配的候选，需核实工作地点）':'未唯一匹配指定年份、工作城市、门店与英文岗位。匹配 '+byYear.length+' 份，不能据此判断口碑。',
     (archive.length?archive:item?[item]:[]).map(terms),
     archive.length?(record.mapMatched?'两年资料指向相同地图，仍需确认具体分店。':record.addressConfirmed?'原件招聘地址一致。园区统一地址仍需核实实际工作点。':'同名同城，实际门店仍待核实。'):'没有可用的同岗位跨年对照。',
     item?.previousHours!=null?'表内上年季节员工均值 '+item.previousHours+' 小时。'+item.previousBasis:'未取得可独立核实的学生工时。','公告不能证明在招、获批或实际排班。');
 add('实际职责与培训',item?'公开材料':'待核实',item?.notes||'请索取新人一周班表示例，核对培训、轮岗、电话、清洁和体力要求。',item?.hoursBasis,item?.alternate?'同季另版标价 '+money(item.alternate.rate)+'，不要自动择高。':'');
 add('城市与工作季','地点参考',location||'未填工作地',d.season||'工作季未填',county&&d.homeCounty?'已带入居住县 '+county[1]+'（'+f+'），交通与服务示例仍按工作地。':county?'工作地提示 '+county[1]+'，下列县级参考只适用于也住在该县的情景。':'请在查雇主页按真实住所选县，跨县与同名地区不代填。',hint||'核对工作期、学校假期、当地淡旺季、首末周到岗和离岗安排。');
 add('住宿与付款安排','待核实','全程床位'+status('housing')+'。个人输入周租 '+money(d.rent)+'。',item?.rentBasis,county&&county[2]!=null?'ACS '+acs.year+' 整户月租中位数 '+money(county[2])+(county[3]!=null?' ± '+money(county[3]):'')+'，仅作背景，不能直接分摊到床位。':'','确认最少计租周数、押金、入住日期，以及换岗后的住宿。');
 add('交通与晚班','地点参考','晚班回程'+status('transit')+'。'+(d.commute!=null?'单程 '+d.commute+' 分钟。':'请填写门到门时间。'),
    lines.length?lines.map(t=>t.agency+' · '+[['ride','单次'],['day','日票'],['month','月票']].filter(([k])=>t[k]!=null).map(([k,n])=>n+' '+money(t[k])).join(' · ')+'。'+t.notes):'暂缺该地票价。查员工班车和最后一班返程，不推定免费。');
 add('日常生活费','地点参考',county?'每餐成本模型，'+field.localMeal(f)+'。2025 年按 21 餐举例每周 '+money(countyCosts.cents[f][2]*21/100)+'，不能当作菜单价。':'尚未确定可用的县级食品口径。',
     menu.slice(0,2).map(x=>x.item+' '+money(x.amount)+' '+x.unit+'。'+x.notes),
     '实际计算只用输入的餐饮、通勤与杂费合计 '+money(d.cost)+' / 周。参考价格未另加。');
 add('收入与周转','条件试算',scenarios.length?scenarios:'仍缺可用的基础时薪或工时。',
     r.reserve==null?'核实首薪前生活费周数及提前缴纳的房租周数。':'首薪前共需准备 '+dollars(r.reserve)+'，扣除可用现金后缺口 '+dollars(r.gap)+'。',
     '按输入的预扣假设和统一周数计算，未计附加收入。排班变化、最低租期或晚发工资请用双岗精算。');
 add('回本与目标','条件试算',r.targetH!=null?(d.target?'达到 '+money(d.target)+' 目标':'收支平衡')+'需平均每周约 '+r.targetH.toFixed(2)+' 小时。':'条件不全，暂无法计算回本工时。',
     d.target>0&&r.targetH!=null?'仅回本约需每周 '+assess({...d,target:0}).targetH.toFixed(2)+' 小时。':'',
     r.maximumRent==null?'':r.maximumRent<0?'参考工时下即使免租也达不到目标。':'参考工时下达标周租上限 '+dollars(r.maximumRent)+'。',
     r.impact!=null?'每周增减一小时，整季约相差 '+dollars(r.impact)+'。':'');
 add('第二份工作','待核实','未纳入回本判断。先与 Sponsor 核对具体工作与开始条件，再核两边班表、休息时间、通勤和真实净增。');
 add('英语练习与文化体验','个人判断',d.talk==='frequent'?'填报的交流机会较多，确认新人也能轮到。':d.talk==='rare'?'填报的交流机会偏少，询问轮岗或社区活动。':'还缺每班与顾客、同事的实际交流时长。',example?'先问是否要独立接听投诉电话，以及能否跟班培训。':'让雇主列举一班最常见的三个对话，确认休息日是否方便出行。');
 add('风险与资料缺口','待核实',issues,r.blocks,r.unknown,r.shock!=null?'少一周工资且押金不退的结余 '+dollars(r.shock)+'。':'缺少压力测试所需的条件。');
 add('个人匹配与下一步','个人判断',r.opportunities,example?'先确认纯白班、淡季最少工时和首薪日期。若只排 28 小时，能否承受这笔差额？':'',r.questions.slice(0,3),'如不能接受夜班、亏损或长途通勤，先核实这些限制。带入个人画像可继续检查硬性条件。');
 add('证据与核实日期','来源','离线资料整理于 '+countyCosts.checked+'。所有金额均以美元计。使用前请核招聘季、来源页码、适用人群和你收到的原件。','未使用私人手记或个人工资单。未核实的结论不能用于预测收入或审批结果。');
 const title=[d.employer,d.role,location].filter(Boolean).join(' · ')||'待补充的岗位';
 const label=(i,s)=>String(i+1).padStart(2,'0')+'　'+s.title+'　〔'+s.kind+'〕';
 const text=['SWT 决策指南 10.0 · '+title,mode,...sections.map((s,i)=>[label(i,s),...s.lines].join('\n')),...refs.map(x=>x.label+'\n'+x.url)].join('\n\n');
 return {title,mode,sections,label,refs,text};
}

function showReport(doc){
 const box=document.getElementById('fullReport');box.replaceChildren();
 const line=(p,k,value)=>{const n=document.createElement(k);n.textContent=value;p.append(n);return n};
 line(box,'small','SWT　/　10.0　·　'+doc.mode);
 line(box,'h1',doc.title);
 doc.sections.forEach((s,i)=>{
  const part=line(box,'div','');part.className='reportItem';
  line(part,'h3',doc.label(i,s));
  for(const v of s.lines)line(part,'p',v);
 });
 for(const ref of doc.refs){
  const a=line(box,'a',ref.label+' ↗');
  a.href=ref.url;a.target='_blank';a.rel='noopener noreferrer';
 }
 location.hash='report';
}
