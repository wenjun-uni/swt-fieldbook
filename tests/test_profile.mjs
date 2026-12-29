import {chromium} from 'playwright-core';
import fs from 'node:fs';
import {pathToFileURL} from 'node:url';
import assert from 'node:assert/strict';
const file=process.argv[2]||'swt-fieldbook/assets/profile.html';
const b=await chromium.launch({executablePath:process.env.CHROME_BIN||undefined,channel:process.env.CHROME_BIN?undefined:'chrome',headless:true});
const err=[];
try{
 const page=await b.newPage({offline:true,acceptDownloads:true});
 page.on('pageerror',e=>err.push(e.message));page.on('dialog',d=>d.accept());page.setDefaultTimeout(4100);
 await page.goto(pathToFileURL(file).href);
 const input=(key,val)=>page.locator('#p-'+key).fill(val+'');
 const read=id=>page.locator('#'+id).innerText();
 const click=id=>page.locator('#'+id).click();
 assert.equal(await page.locator('#save').isDisabled(),true);
 await click('demo');console.log(await read('stats'),await read('details'));
 assert.match(await read('stats'),/608\.00/);
 assert.match(await read('stats'),/−\$544\.00/);
 assert.match(await read('stats'),/−\$102\.80/);
 assert.match(await read('stats'),/\$350\.00/);
 assert.match(await read('details'),/−\$808\.00/);
 assert.match(await read('lessons'),/新人班次/);
 for(const width of [320,375,768,1024,1440]){
  await page.setViewportSize({width,height:820});
  assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth+1));
 }
 assert.equal(await page.evaluate(()=>loadOffer({goal:'save'},false)),false);
 await input('pay',3999);assert.match(await read('lessons'),/冲突/);
 await input('pay',3980);
 const wait=page.waitForEvent('download');await click('save');
 const dl=await wait;const obj=JSON.parse(fs.readFileSync(await dl.path(),'utf8'));
 assert.equal(obj.review.actualMin,25);assert.equal(obj.demo,true);assert.equal(obj.locked,true);
 await click('lock');assert.equal(await page.locator('#p-totalHours').inputValue(),'');
 await input('pct',100);assert.ok(await page.locator('#save').isDisabled());await input('pct',10);
 await input('lower',40);assert.ok(await page.locator('#save').isDisabled());
 await click('clear');
 const importFile=o=>page.locator('#file').setInputFiles({name:'a.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(o))});
 await importFile({...obj,unknown:0});await page.getByText(/未载入。/).waitFor();
 await importFile(obj);await page.getByText(/已载入虚构样例。/).waitFor();
 assert.equal(await page.locator('#p-totalHours').inputValue(),'280');
 assert.equal(await page.evaluate(()=>snapshot().plan.lower),24);
 assert.equal(await page.evaluate(()=>{
  const data=snapshot();data.plan.cash='1000';return verify(data)}),false);
 await click('clear');
 const a=await page.evaluate(()=>loadOffer({state:'ME',place:'no freeform',rate:15,tip:'no',weeks:12,goal:'english',talk:'rare',transit:'unknown',housing:'no',lower:20},false));
 assert.ok(a);assert.match(await read('checks'),/轮岗/);assert.match(await read('checks'),/床位/);
 assert.equal(await page.evaluate(()=>snapshot().plan.place),undefined);
 assert.equal(await page.evaluate(()=>snapshot().plan.transit),null);
 await click('lock');await input('actualNet','-200');
 assert.match(await read('details'),/−\$200\.00/);
 assert.deepEqual(err,[]);
 console.log('profile tests passed')
}finally{await b.close()}
