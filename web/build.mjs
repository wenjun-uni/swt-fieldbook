import {readFileSync as read,writeFileSync as write} from 'node:fs';
import {marked} from 'marked';
const get=p=>read(p.startsWith('swt-fieldbook/')?p:'web/'+p,'utf8'), out=(p,s)=>write(app+'assets/'+p+'.html',s);
const app='swt-fieldbook/',css=get('theme.css');
const md=s=>marked.parse(s).replaceAll('<table>','<div class="tbl"><table>').replaceAll('</table>','</table></div>').replaceAll('href="https','target="_blank" rel="noopener noreferrer" href="https');
const head=(title,links)=>`<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="referrer" content="no-referrer"><title>${title}</title><style>${css}</style><body><nav><div class="navin"><b>SWT <i>／</i> 决策指南</b><div class="row">${links}</div></div></nav><main id="top">`;
const foot='</main></body></html>';
const dataset=key=>JSON.stringify(JSON.parse(get(app+'references/'+key+'.json'))).replaceAll('<','\\u003c');
const docs=[
['screen','逐行核对 Offer','核对英文原文、三份材料和退款，找出工时与租金冲突。','材料核对'],
['conversation','英语面谈练习','52 个问题，练追问和自评。录音回放可选。','面试与日常'],
['budget','比较两份岗位','模拟工时变化，先判断发薪前够不够用。','离线计算器'],
['paycheck','核对工资单','对照打卡、工资单与到账，生成双语询问信。','离线计算器'],
['story','留下一件真事','把当时经历和今天的反思分别记下，保存在自己的设备。','本地手记'],
['profile','个人画像与回国复盘','设定不能妥协的条件，锁定计划，对照实际偏差。','本地档案'],
['lookup','查雇主与当地开销','查原始岗位材料、整户月租、公交和食品预算。','公开资料'],
['report-guide','完整报告的 15 项依据','核实原件、解释现金差异，找出会改变选择的信息。','报告方法'],
['lease','看懂租约和付款日','对照各期房租、押金和发薪时间，找出资金最紧的一天。','签约前'],
['employers','怎么看历史工时','区分往年填报与本人实绩，核实雇主与具体门店。','证据说明'],
['costs','怎样使用县级房租','按住宿县查看整户月租和误差，另查员工床位。','数据口径'],
['data','公开资料与更新','看懂来源和局限，了解如何更新。','数据口径'],
['profile-guide','个人档案使用说明','比较目标与实际差距，保护私有记录。','复盘方法'],
['decision','怎样判断适合度','为什么同一个岗位，目标不同，建议会变？','分析方法'],
['cohorts','比对同岗经历','按门店、岗位和工作季筛选，记录不足时保留问题。','案例与偏差'],
['prepare','准备申请与面签','用日期计算器检查冲突，再核退款和表单。','报名前'],
['choose','岗位与住房','算一算能否赶上末班车，再确认工时和房租。','签约前'],
['towns','十地通勤指南','从 Ocean City 到 Juneau，查末班、换乘和运营季。','去哪里'],
['states','各州劳动部门','按州缩写或中文州名查找工作地的官方入口。','50 州与特区'],
['rehearse','英语情景练习','练面试、改班、房东没留钥匙和工资更正。','开口练习'],
['living','抵美、求助和返程','落地第一周、生活突发情况、换岗与离境前的核对。','在美国'],
['afterwork','工作之外的夏天','交朋友、规划休息日、核算优惠和旅行分账。','社交和旅行'],
['settle','读懂实发差额','工资单不同于银行到账，先找对应的发薪周期。','发薪日'],
['money','记录预算与实际','按用途拆开工作和旅行的收支，定位偏差。','预算与账本'],
['journal','留下自己的经历','一个事件可有多种依据。含 Codex 手记与复核稿说明。','回国复盘'],
['evidence','查证与分享','区分旧经验、当季条件和仍需核实的规则。','资料核实']];
const examples=['walkthrough.md','cohorts-demo.csv','calendar.json','shift-demo.json','review-demo.json','offers.json','ledger.csv'];
let body=docs.slice(7).map(([id,name])=>{
const html=md(get(app+'references/'+(id==='profile-guide'?'profile':id==='report-guide'?'report':id)+'.md')).replace('</h1>', '</h1>'+ (['choose','prepare'].includes(id)?get('widgets.html').split('<hr>')[id==='choose'?0:1]:'')).replace(/href="(?:\.\.\/assets\/)?([\w-]+)\.(md|html)"/g,'href="#$1"').replaceAll('href="../examples/','href="#ex-');
return `<article data-art="${id}" hidden>${html}<a class="topbtn" href="#home">← 返回岗位判断</a></article>`}).join('')+
examples.map(s=>s==='walkthrough.md'?`<article hidden data-art="ex-walkthrough.md">${md(get(app+'examples/'+s))}<a href="#home">返回岗位判断</a></article>`:`<article hidden data-art="ex-${s}"><h1>虚构演练 · ${s}</h1><pre>${get(app+'examples/'+s)}</pre><a href="#home">全部主题</a></article>`).join('');
for(const [key,name] of docs.slice(0,6)){
 const html=get(app+'assets/'+key+'.html').replaceAll('&','&amp;').replaceAll('"','&quot;').replaceAll('<','&lt;');
 body+=`<div data-art="${key}" hidden><iframe allow="microphone 'self'" title="${name}" srcdoc="${html}"></iframe></div>`;
}
body+=get('lookup.html')+'<div data-art="report" hidden><div class="tabs"><a href="#home">← 调整输入</a><button id="printD">打印或存为 PDF</button><button id="exportD">下载文字报告</button></div><div id="fullReport"></div><div class="tabs"><a href="#home">← 返回岗位判断</a></div></div>';
function mini(){
 const $=id=>document.getElementById(id);
 const mins=iso=>Date.parse(iso+'Z')/60000;
 function bus(){
 let [end,last,c,w,b,d]=Array.from($("busWidget").querySelectorAll("input")).map((x,i)=>x.value&&x.validity.valid?(i<2?mins(x.value):Number(x.value)):NaN);
 let y=$("busAnswer"), t=last-end-c-w;
 if(![t,b,d].every(Number.isFinite)||Math.abs(last-end)>=1440){y.textContent='请补齐输入，核对跨午夜日期、发车时刻与分钟数。';return}
 function show(v){return v<0?'晚于发车 '+(-v)+' 分钟。':v===0?'到站时刚好发车，不能保证赶上。':'距发车还有 '+v+' 分钟，'+(v>=b?'符合候车目标。':'比预留目标少 '+(b-v)+' 分钟。')}
 y.textContent='正常到站时，'+show(t)+' 多耽误 '+d+' 分钟后，'+show(t-d)
 }
 $("busWidget").oninput=bus;bus();
 const demo=[['适用项目窗口','2027-06-01','2027-09-15'],['校假','2027-06-24','2027-09-02'],['DS-2019 项目期','',''],['岗位期间','2027-06-21','2027-08-31'],['本人可在岗','2027-06-26','2027-08-30']];
 $("daysInput").innerHTML=demo.map(([nm,a,b])=>'<label>'+nm+' · 起<input type="date" value="'+a+'"></label><label>'+nm+' · 止<input type="date" value="'+b+'"></label>').join('');
 function span(){
 let left=[],right=[],missing=[],err=[],res=$("dateAnswer"),days=Array.from($("daysInput").querySelectorAll("input"));
 for(let i=0;i<demo.length;i++){
 let [a,b]=days.slice(2*i,2*i+2),x=a.valueAsNumber,y=b.valueAsNumber;
 if(a.validity.badInput||b.validity.badInput||x>y||Number.isFinite(x)!==Number.isFinite(y))err.push(demo[i][0]);
 else if(!Number.isFinite(x))missing.push(demo[i][0]);else{left.push(x);right.push(y)}
 }
 const iso=t=>new Date(t).toISOString().slice(0,10);
 if(err.length){res.textContent='请核对起止日期：'+err.join('、');return}
 if(!left.length){res.textContent='请至少填写一个完整的时间段。';return}
 let a=Math.max(...left),b=Math.min(...right),n=Math.max(0,(b-a)/86400000+1);
 res.textContent=(n?'暂算 '+iso(a)+' 至 '+iso(b)+'，共 '+n+' 个日历日。':'目前没有重叠日期。')+(missing.length?' 仍缺 '+missing.join('、')+'。':'');
 }
 $("daysInput").oninput=span;span();
}

function portal(){
 const $=s=>document.querySelector(s),$$=s=>Array.from(document.querySelectorAll(s));
 function show(){const k=location.hash.slice(1);if(k==="home"){$("#match").value="";$("#match").oninput()}const matches=$$('[data-art]').filter(s=>s.dataset.art===k);
 const speech=$('[data-art="conversation"]');
 if(!speech.hidden&&k!=='conversation')speech.querySelector('iframe').contentWindow.dispatchEvent(new Event('swt-leave'));
 $('#home').hidden=!!matches.length;$('#reader').hidden=!matches.length;
 $$('[data-art]').forEach(a=>a.hidden=a!==matches[0]);if(k==='openLibrary')$('#openLibrary').scrollIntoView();else window.scrollTo(0,0)}
 $('#match').oninput=()=>{let result=0;const term=$('#match').value.trim().toLowerCase();
 $$('[data-link]').forEach(el=>{const a=$$('[data-art]').find(s=>s.dataset.art===el.dataset.link);
 const txt=[el.textContent,a.querySelector('iframe')?.srcdoc||a.textContent].join(' ').toLowerCase();
 el.hidden=!txt.includes(term);if(!el.hidden)result++});
 $('#status').textContent=result?('找到 '+result+' 个主题'):'没有匹配的主题，请试试“工时”“押金”或英文州名。'};
 document.querySelector('nav a[href="#home"]').addEventListener('click',()=>{if(location.hash==='#home')show()});window.addEventListener('hashchange',show);show();
}
out('index',head('SWT · 岗位决策指南','<a href="#home">岗位判断</a><a href="#lookup">查雇主与开销</a><a href="#profile">画像与复盘</a><a href="#screen">看 Offer</a><a href="#budget">双岗精算</a><a href="#conversation">练英语</a><a href="#paycheck">核工资</a><a href="#living">求助</a><a href="#openLibrary">全部工具</a>')+`<div id="home">${get('decision.html')}<div id="openLibrary"><div class="eyebrow">SUMMER WORK TRAVEL</div><h2>从申请到回国，按需查找</h2><p>演练数据均为虚构，公开岗位另附原始链接。先清空示例再填个人条件。表单之间仅在主动选择时带入数据。页面刷新会重置，想留存的结果请下载。官方信息需联网复核。</p><div class="row" style="margin-top:22px"><input id="match" type="search" aria-label="搜索主题" placeholder="搜索主题与正文，例如 退押金、通勤、J-1"><span id="status" class="small" role="status"></span></div></div>
<div class="cards">${docs.map(([id,name,desc,cat],n)=>`<a data-link="${id}" href="#${id}" class="card" ${n<7?'style="background:#e2ebd9;border-color:#aac1ae"':''}><span class="minor">${String(n+1).padStart(2,'0')}　${cat}</span><strong>${name}</strong><p>${desc}</p><em>${n<7?'打开工具':'阅读指南'} →</em></a>`).join('')}</div>
<p class="small">资料核对日 2026-12-29　·　这是独立可读的离线版。手记数据库、命令行工具和 AI 对话需另用完整 Skill 包。个人档案不会出现在这份文件中。</p></div>
<div id="reader" hidden>${body}</div><script>(${portal.toString()})();(${mini.toString()})();</script><script>${get('decision.js')}
const geo=${get(app+'references/regions.json')};
const townChecks=${get('townChecks.json')};
const offers=${dataset('employers')};
const acs=${dataset('costs')};
const prices=${dataset('prices')};
const countyCosts=${dataset('local')};
const places=${dataset('places')};
${get('field.js')}
${get('report.js')}
${get('dashboard.js')}
${get('lookup.js')}</script>`+foot);
