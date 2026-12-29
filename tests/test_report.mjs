// From repository root: node tests/test_report.mjs [report1.html] [report2.html]
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {pathToFileURL} from 'node:url';
import {chromium} from 'playwright-core';

const fixture={
  title:'Cedar Point · Lifeguard',location:'Sandusky · OH · 2026',date:'2026-09-01',
  sections:Array.from({length:15},(_,i)=>({
    title:['先看结论','原件与证据','历年公开岗位','周薪与工时','净结余与预算'][i]||'雇主与生活成本分析',
    lines:i===1?['</script><img src=x onerror=alert(1)>']:['参考情景接近回本线。确认培训工时、周薪口径和最低计租周数后，再核算全季预算。'],
    headers:['常规工时','基础时薪','净结余','临界工时','支出','参考口径'],
    rows:[['32 h','$15.00','$46.50','31.69 h','$5,043.00','按首周培训计算']],
    links:[{title:'公开招聘页面',url:'https://example.org/job'},{title:'错误链接',url:'javascript:alert(1)'}]
  })),
  data:{rate:15,hours:32,trainingHours:25,trainingWeeks:1,rent:84,food:80,transport:0,other:25,upfront:2500,
    arrival:100,gear:75,departure:100,travel:0,deposit:0,pct:10,weeks:12,rentTiming:"payroll",firstPayDay:21,payPeriod:2},
  finance:{base:{net:46.5,reserve:2990,regularHours:32}},audit:['已核对预算。']
};
const template=fs.readFileSync('swt-fieldbook/assets/offer-report.html','utf8');
assert.equal(template.split('__REPORT_DATA__').length,2);
const budget=fs.readFileSync('swt-fieldbook/assets/budget.html','utf8');
const calc=budget.slice(budget.indexOf('function calc(o,i)'),budget.indexOf('function render()')).trim();
assert.ok(calc.length>1000&&template.includes(calc),'Offline report must reuse the budget engine');
const browser=await chromium.launch({headless:true,executablePath:process.env.CHROME_BIN||undefined,
  channel:process.env.CHROME_BIN?undefined:'chrome'});
try{
  for(const file of [null,...process.argv.slice(2)]){
    const page=await browser.newPage({viewport:{width:1280,height:900},offline:true});
    const issues=[];
    page.setDefaultTimeout(4200);
    page.on('pageerror',e=>issues.push(e.message));
    page.on('request',q=>{if(/^https?:/.test(q.url()))issues.push(q.url())});
    page.on('dialog',d=>{issues.push(d.message());d.dismiss()});
    if(file)await page.goto(pathToFileURL(file).href);
    else await page.setContent(template.replace('__REPORT_DATA__',()=>JSON.stringify(fixture).replaceAll('<','\\u003c')));
    assert.deepEqual(issues,[]);
    const el=id=>page.locator('#'+id),text=id=>el(id).innerText(),fill=(id,v)=>el('f-'+id).fill(String(v));
    assert.equal(await page.locator('article').count(),15);
    if(file){
      const checks=await page.evaluate(()=>({
        count:r.sourceCompare?.rows.filter(x=>Object.keys(x.differences||{}).length).length,
        n:r.sourceCompare?.rows.length,cases:r.rotation?.cases?.length||0
      }));
      if(checks.n)assert.ok((await text('cross')).includes('有差异的记录 '+checks.count+' 条'));
      assert.equal(await page.locator('#rotation button').count(),checks.cases);
      if(checks.cases>1){
        const last=page.locator('#rotation button').last();
        await last.click();
        assert.equal(await last.getAttribute('aria-pressed'),'true');
        assert.ok((await page.locator('#rotation summary').innerText()).includes('第 '+checks.cases+' 档'));
        assert.equal(await page.locator('#rotation details').evaluate(el=>el.open),true);
        assert.equal(await page.locator('#rotation details tbody tr:visible').count(),await page.evaluate(()=>r.rotation.weeks));
        await page.locator('#rotation summary').click();
      }
    }
    assert.equal(await page.locator('nav a[href^="#chapter-"]').count(),15);
    assert.equal(await page.locator('img,iframe,script[src],a[href^="javascript:"]').count(),0);
    assert.ok(await text('title'));
    assert.equal(await page.evaluate(()=>[...document.links].every(a=>a.hash&&a.getAttribute('href').startsWith('#')?
      !!document.getElementById(a.hash.slice(1)):/^https?:/.test(a.href)&&a.rel.includes('noreferrer'))),true);
    if(!file){
      assert.match(await text('chapter-02'),/<img src=x/);
      assert.equal(await page.locator('.refs a').count(),15);
    }
    for(const width of [320,375,768,810,1280]){
      await page.setViewportSize({width,height:900});
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),'overflow '+width);
    }
    await page.setViewportSize({width:375,height:800});
    await page.waitForFunction(()=>!document.getElementById('toc').open);
    await page.locator('#toc summary').click();
    await page.locator('nav a[href="#chapter-08"]').click();
    await page.waitForFunction(()=>location.hash==='#chapter-08'&&!document.getElementById('toc').open);
    await page.setViewportSize({width:1280,height:900});
    if(await page.locator('#readout:visible').count()){
      await page.locator('#readout summary').click();
      assert.ok(await page.locator('#readout li').count());
      await page.locator('#readout summary').click();
    }
    if(await page.locator('#bounds button').count()){
      assert.equal(await el('f-hours').inputValue(),'');
      const first=await page.evaluate(()=>r.review.examples[0].hours);
      await page.locator('#bounds button').first().click();
      assert.equal(await el('f-hours').inputValue(),String(first));
      await el('reset').click();
      assert.equal(await el('f-hours').inputValue(),'');
    }
    const path=await page.evaluate(()=>r.seasonPath);
    if(path?.cases?.length){
      const box=el('season-path');
      const choices=box.locator('.picks button');
      assert.equal(await choices.count(),path.cases.length);
      await box.locator('summary').click();
      for(const [i,item] of path.cases.entries()){
        await choices.nth(i).click();
        assert.equal(await choices.nth(i).getAttribute('aria-pressed'),'true');
        assert.equal(await box.locator('details tbody tr').count(),item.weekly.length+item.checks.length);
        const usd=n=>n.toLocaleString('en-US',{style:'currency',currency:'USD'});
        assert.equal(await box.locator('strong').first().innerText(),usd(item.gross));
        if(item.remaining!=null){
          for(const toggle of await box.locator('.options input').all()){
            await toggle.check();
            const value=(Math.round(item.remaining*100)+Number(await toggle.getAttribute('value')))/100;
            assert.equal(await box.locator('strong').last().innerText(),usd(value));
            await toggle.uncheck();
          }
        }
      }
      await choices.first().click();
      await box.locator('summary').click();
    }
    const start=await text('live'),summary=await text('facts');
    const net=await page.evaluate(()=>r.finance.base.net);
    if(net!=null){
      assert.match(await text('outTitle'),/全季净结余/);
      assert.equal(await text('amount'),net.toLocaleString('en-US',{style:'currency',currency:'USD'}));
      const expected=await page.evaluate(()=>r.finance.base);
      if(expected.reserve!=null){
        const reserve=expected.reserve.toLocaleString('en-US',{style:'currency',currency:'USD'});
        assert.ok((await text('timing')).includes(reserve));
      }
      if(expected.back!=null)assert.ok((await text('timing')).includes('第 '+expected.back+' 天起'));
    }else assert.doesNotMatch(await text('outTitle'),/全季净结余/);
    await page.locator('.cta').click();
    await page.locator('#more summary').click();
    if(!file){
      assert.match(await text('note'),/31\.69/);
      assert.equal(await page.locator('#bars .bar').count(),5);
      assert.match(await text('timing'),/21 天.*2,990\.00.*91 天/);
      await page.locator('#flow summary').click();
      assert.match(await page.locator('#flow tbody tr:last-child').innerText(),/91.*46\.50/);
      await page.evaluate(()=>{d.firstPayDay=null; recalc()});
      assert.equal(await page.locator('#flow').count(),0);
      assert.match(await text('timing'),/首薪日期/);
      assert.doesNotMatch(await text('timing'),/2,990|91 天/);
      await page.evaluate(()=>{d.firstPayDay=21; d.rentTiming='weekly'; recalc()});
      assert.match(await text('timing'),/3,242\.00/);
      await page.evaluate(()=>{d.rentTiming='payroll'; recalc()});
      await el('off').check();
      assert.equal(await text('amount'),'-$385.50');
      assert.match(await text('note'),/第 2 周无薪.*34\.86/);
      assert.match(await text('timing'),/未能持续回本/);
      await el('off').uncheck();
      await fill('deposit',200);await fill('refund',200);
      assert.equal(await text('amount'),'$46.50');
      assert.match(await text('timing'),/押金退款日/);
      assert.equal(await page.locator('#flow').count(),0);
      await el('reset').click();
      await fill('hours',33);assert.equal(await text('amount'),'$195.00');
      await fill('rent',90);assert.equal(await text('amount'),'$123.00');
      await fill('weeks',10);assert.equal(await text('amount'),'-$378.00');
      await fill('minRentWeeks',12);assert.equal(await text('amount'),'-$558.00');
      await fill('upfront','');assert.equal(await text('amount'),'$1,942.00');
      assert.match(await text('outTitle'),/可覆盖/);assert.match(await text('note'),/项目费/);
      await fill('pct','');assert.equal(await text('amount'),'');
      await fill('pct',10);await fill('deposit',100);await fill('refund',150);
      assert.match(await text('note'),/大于押金/);
      await fill('trainingWeeks',11);assert.match(await text('note'),/培训周数/);
    }
    await el('reset').click();
    await fill('rate','');assert.equal(await text('amount'),'');
    assert.match(await text('note'),/基础时薪/);
    assert.equal(await text('facts'),summary);
    await el('reset').click();assert.equal(await text('live'),start);
    await page.emulateMedia({media:'print'});
    assert.equal(await el('try').isVisible(),false);
    assert.equal(await page.locator('article:visible').count(),15);
    const pdf=await page.pdf({format:'A4',printBackground:true});
    assert.ok(pdf.length>10000&&pdf.toString('ascii',0,4)==='%PDF');
    assert.deepEqual(issues,[]);
    await page.close();
    console.log('SWT 11.0 report passed:',file||'synthetic input');
  }
  const page=await browser.newPage({offline:true,viewport:{width:360,height:820}});
  const problems=[];
  page.on('pageerror',e=>problems.push(e.message));
  const fixed=structuredClone(fixture);
  delete fixed.data.rent;
  fixed.data.seasonRent=1008;
  fixed.lease={suppressWeekly:true};
  fixed.earnings={rows:[{label:'Cash',hours:32,cash:320,tips:null,gross:320},
    {label:'Tips',hours:32,cash:320,tips:250,topUp:0,gross:570}],overtime:{difference:2.5,listed:15,exampleCash:17.5,cash45:487.50}};
  fixed.comparison={weeks:16,pct:10,deposit:500,examples:[{remaining:[287.52,487.52]},{remaining:[3887.52,4087.52]}],
    rents:[{label:'A',value:3000},{label:'B',value:2800}],wait:[{weeks:2,needs:915.06,fronted:1165.06},{weeks:3,needs:1247.59,fronted:1497.59}]};
  fixed.season={flows:[7,14].map((day,i)=>({
    option:i+1,start:'2028-06-01',weeks:12,firstDay:day,firstDate:i?'2028-06-14':'2028-06-07',
    peak:i?1500:1220,peakDate:'2028-06-14',beforeFirst:i?1450:1080,
    payments:[{date:i?'2028-06-11':'2028-06-10',rent:1008,deposit:0,total:1008}]
  }))};
  await page.setContent(template.replace('__REPORT_DATA__',()=>JSON.stringify(fixed).replaceAll('<','\\u003c')));
  const read=id=>page.locator('#'+id).innerText();
  assert.equal(await read('amount'),'$46.50');
  assert.equal(await read('view-gross'),'$320.00');
  assert.equal(await read('view-remaining'),'$287.52');
  for(const selector of await page.locator('#contrast .selectors>div').all())await selector.locator('button').last().click();
  assert.equal(await read('view-gross'),'$570.00');
  assert.equal(await read('view-wait'),'$1,247.59');
  assert.equal(await read('view-remaining'),'$4,087.52');
  assert.equal(await read('view-ot'),'$17.50');
  assert.equal(await read('amount'),'$46.50');
  assert.match(await read('detail'),/整季计租一次/);
  assert.equal(await page.locator('#f-minRentWeeks,#flow').count(),0);
  assert.match(await read('rent-plan'),/2028-06-10/);
  await page.locator('#rent-plan button').last().click();
  assert.match(await read('rent-plan'),/2028-06-11/);
  assert.doesNotMatch(await read('rent-plan'),/2028-06-10/);
  await page.locator('#f-weeks').fill('10');
  assert.equal(await read('amount'),'-$607.50');
  await page.locator('#reset').click();
  assert.equal(await read('amount'),'$46.50');
  await page.evaluate(()=>{r.lease.depositTerms={total:0,refundCap:0};recalc()});
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
  assert.deepEqual(problems,[]);
  await page.close();
  console.log('SWT 11.0 seasonal rent and payment calendar passed');
} finally {await browser.close()}
