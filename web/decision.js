/* Scenario arithmetic. Amounts in cents. No historical or geographic priors. */
function assess(d) {
 const money=n=>Math.round(n*100+1e-7), value=x=>Number.isFinite(x)&&x>=0, has=(...keys)=>keys.every(k=>value(d[k]));
 const out={blocks:[],unknown:[],questions:[],opportunities:[],scenarios:[],targetH:null,maximumRent:null};
 const gate=(k,missing,no,q)=>{if(d[k]==='no')out.blocks.push(no);if(!['yes','no'].includes(d[k]))out.unknown.push(missing);if(d[k]!=='yes')out.questions.push(q)};
 gate('housing','住宿尚未落实','当前没有落实可入住的住房。','Is a bed confirmed for my entire stay, and what happens to my housing if my shifts change?');
 gate('transit','晚班回程未核实','现有班次和回程安排有冲突。','What time do closing staff actually leave, and how can I get home after the last shuttle?');
 gate('sponsor','Sponsor 对具体门店和岗位的确认状态不明','该岗位还未获 Sponsor 确认，不能据此安排开工。','Has the sponsor confirmed this employer, worksite and role for my program dates?');
 if(d.late==='no'&&d.closing!=='no'){
  if(d.closing==='yes')out.blocks.push('岗位有夜班，与你不能上夜班的限制冲突。');
  else out.unknown.push('你不接受夜班，尚未核实最晚下班和轮班安排。');
  out.questions.unshift('What is the latest time I would finish, and can daytime-only shifts be confirmed in writing?');
 }
 if(d.commute>0&&value(d.limit)&&d.commute>d.limit)out.blocks.push('通勤超过你设的单程上限 '+(d.commute-d.limit)+' 分钟。');
 if(value(d.limit)&&!value(d.commute))out.unknown.push('没有门到门的通勤时间');
 if(d.basis!=='minimum')out.questions.push('Is there a written minimum? How many hours did people in this role actually work in the quietest weeks?');
 if(d.basis!=='expected'&&d.basis!=='minimum')out.unknown.push('参考工时还没有书面依据');
 if(d.tip!=='no')out.questions.push('What is the base wage before tips, and how are training shifts and tips paid?');
 if(d.tip==='unknown')out.unknown.push('请确认所填的是基础时薪，不能把预估小费计入保底。');
 if(d.tip==='included'){out.unknown.push('时薪包含未拆分的小费，暂不用于测算。')}
 if(d.goal==='english'){
  if(d.talk==='frequent')out.opportunities.push('按你提供的信息，岗位常与顾客交流。核对新员工能否实际轮到这些班。');
  else if(d.talk==='rare')out.opportunities.push('岗位交流少，和练口语的目标有落差。问清轮岗和工作之外的交流机会。');
  else out.unknown.push('练英语是首要目标，但没有一班实际对话的频次。');
  out.questions.unshift('During a typical shift, which conversations will I handle in English? Can I rotate duties?');
 }
 if(d.goal==='life'){
  out.questions.unshift('Can you share an example week including days off, transport and access to groceries?');
  out.opportunities.push(value(d.commute)?'按每天往返、每周上班五天举例，每周通勤约 '+(d.commute/6).toFixed(1)+' 小时。':'比较周末与夜间的可达性，勿只看地图距离。');
 }
 if(d.goal==='risk')out.questions.unshift('What are the exact first payday, deposit refund terms and backup arrangements if my start is delayed?');
 if(d.goal==='save')out.questions.unshift('Could you itemize all deductions and confirm which hours, if any, are guaranteed in writing?');
 if(!d.place)out.unknown.push('州内城市与具体工作地点未确定');
 if(!d.role)out.unknown.push('具体岗位职责未补充');
 if(!d.season)out.unknown.push('缺工作季及年份，需核对当季规则');
 if(!d.state)out.unknown.push('尚未选工作州');
 const keys={rate:'基础时薪',weeks:'周数',rent:'周租',cost:'每周其他必要支出',fee:'不可退费用',pct:'预扣假设',trip:'旅行开支',deposit:'押金',returnAmt:'预计退还额'};
 const missing=Object.keys(keys).filter(k=>!has(k)).map(k=>keys[k]);
 if(missing.length)out.unknown.push('全季核算缺 '+missing.join('、'));
 if(!has('lower','mid','upper'))out.unknown.push('工时情景不完整，只展示已填的情景。');
 // Only legacy callers omit the rent field. A blank on the form is unknown.
 const advance=Object.hasOwn(d,'rentBridge')?d.rentBridge:d.bridge;
 if(!has('cash','bridge')||!value(advance))out.unknown.push('周转需填可用资金、首薪前生活费及预付租金周数。全额随薪扣租且不预付时，预付租金填 0。');
 if(has('bridge','rent','cost','fee','deposit')&&value(advance)){
   out.reserve=money(d.fee)+money(d.deposit)+d.bridge*money(d.cost)+advance*money(d.rent);
   if(has('cash'))out.gap=Math.max(0,out.reserve-money(d.cash));
 }
 if(out.gap>0)out.blocks.push('仅按已列前期支出，首薪前还缺 $'+(out.gap/100).toFixed(2)+'。');
 if(has('rate')&&d.tip!=='included'){
  const weekCost=has('rent','cost')?money(d.rent)+money(d.cost):null;
  // Rate (cents) × hours (hundredths) × remaining share (basis points).
  const rate=has('pct')?BigInt(money(d.rate))*BigInt(10000-money(d.pct)):0n;
  const wages=(h,w)=>Number((rate*BigInt(money(h))*BigInt(w)+500000n)/1000000n);
  const fixed=missing.length?null:d.weeks*weekCost+money(d.fee)+money(d.trip)+money(d.deposit)-money(d.returnAmt);
  for(const [key,label] of [['lower','低工时'],['mid','参考'],['upper','高工时']]){
   if(!has(key))continue;
   const hours=d[key],gross=Math.floor((money(hours)*money(d.rate)+50)/100),net=fixed===null?null:wages(hours,d.weeks)-fixed;
   out.scenarios.push({key,label,hours,gross,net});
   if(key==='mid'&&net!==null){
    out.impact=wages(1,d.weeks);
    out.shortfall=net-money(d.target||0);
    out.shock=wages(hours,d.weeks-1)-fixed-money(d.returnAmt);
    if(value(d.target))out.maximumRent=Math.floor((net-money(d.target)+money(d.rent)*d.weeks)/d.weeks);
   }
  }
  if(fixed!==null&&rate>0){
   const need=BigInt(fixed+money(d.target||0))*1000000n,per=rate*BigInt(d.weeks);
   out.targetH=need===0n?0:Number((need-500000n+per-1n)/per)/100;
   if(value(d.upper)&&wages(d.upper,d.weeks)<fixed+money(d.target||0))out.blocks.push('即使达到所填最高工时，结余仍达不到'+(value(d.target)?'你的目标。':'收支平衡。'));
  }
 }
 const m=out.scenarios.find(s=>s.key==='mid'),l=out.scenarios.find(s=>s.key==='lower');
 if(d.goal==='risk'&&l?.net<0)out.blocks.push('低工时情景出现亏损。你把控制风险放在首位，应先核实最低工时。');
 if(d.goal==='save'&&value(d.target)&&m&&m.net!==null&&out.shortfall<0)out.opportunities.push('按参考工时距离目标还差 $'+(-out.shortfall/100).toFixed(2)+'，先核实工时和住房两项能否改善。');
 if(d.goal==='save'&&m&&m.net!==null&&value(d.target)&&out.shortfall>=0)out.opportunities.push('参考工时下高出目标 $'+(out.shortfall/100).toFixed(2)+'。请再看低工时能否承受。');
 if(d.goal==='risk'&&value(out.gap)&&out.gap===0)out.opportunities.push('首薪前已列出的支出有资金覆盖，仍需核实开工延迟及下一次房租到期日。');
 if(d.goal==='life'&&d.transit!=='yes')out.opportunities.push('晚班回程是首要核实项。拿最后一班车的发车时间，减去收尾和步行时间再判断。');
 if(d.basis==='minimum'&&l&&m&&l.hours<m.hours)out.opportunities.push('低工时低于所填书面下限，这一档只模拟约定未落实时的风险。');
 if(m&&m.net!=null&&out.shock<0)out.opportunities.push('若整季少一个有薪周且押金没有退回，按参考工时计算会出现亏损。');
 out.title=out.blocks.length?'有条件尚未满足':out.unknown.length?'仍有信息待核实':'可进入下一轮核对';
 return out;
}
if(typeof module!=='undefined')module.exports=assess;
