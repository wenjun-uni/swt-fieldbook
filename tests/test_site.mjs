import {chromium} from 'playwright-core';
import fs from 'node:fs';
import {pathToFileURL} from 'node:url';
import {execFileSync} from 'node:child_process';
import assert from 'node:assert/strict';
fs.mkdirSync('trial',{recursive:true});
const tmp=fs.mkdtempSync('trial/check-');
const b=await chromium.launch({executablePath:process.env.CHROME_BIN||undefined,channel:process.env.CHROME_BIN?undefined:'chrome',headless:true});
try{
let page=await b.newPage({viewport:{width:1240,height:865},offline:true,acceptDownloads:true});
const err=[];page.on('pageerror',e=>err.push(e.message));page.on('console',m=>{if(m.type()==='error')err.push(m.text())})
{const id='book';page.setDefaultTimeout(5500);
await page.goto(pathToFileURL('swt-fieldbook/assets/index.html').href)
await page.screenshot({path:'trial/'+id+'.png'});
const bad=(await page.evaluate(()=>Array.from(document.links).filter(l=>l.getAttribute('href').startsWith('#')?!document.getElementById(l.hash.slice(1))&&![...document.querySelectorAll('[data-art]')].some(d=>d.dataset.art==l.hash.slice(1)):!l.href.startsWith('https')).map(l=>l.href)));
assert.deepEqual(bad,[]);const widthTest=async (p)=>{let width=await p.evaluate(()=>[document.body.scrollWidth,innerWidth]);assert(width[0]<=width[1]+1,JSON.stringify(width)+' overflow')};
{
await widthTest(page)
assert.equal(await page.locator('#d-state option').count(),52);
assert.match(await page.locator('#strips').innerText(),/608\.00/);
assert.match(await page.locator('#numsD').innerText(),/34.73.*\n?.*100.80[\s\S]*102.80/);
assert.match(await page.locator('#localD').innerText(),/West Ocean City/);
for (const [g,v] of [['english','落差'],['life','4.2 小时'],['risk','亏损'],['save','392.00']]) {
 await page.locator('[data-goal="'+g+'"]').click();
 assert.ok((await page.locator('#spineD').innerText()).includes(v))
}
const dr=page.waitForEvent('download',{timeout:4500});
await page.locator('#downD').click();await (await dr).saveAs('trial/report.txt');
assert.ok(fs.readFileSync('trial/report.txt','utf8').includes('34.73'))
await page.locator('#newD').click();
assert.equal(await page.locator('#d-rate').inputValue(),'')
assert.ok(!(await page.locator('#strips').innerText()).includes('608'))
await page.locator('#d-place').fill('<img src=x onerror=alert(1)>')
assert.equal(await page.locator('#whereD img').count(),0)
await page.locator('#d-rate').fill('19')
await page.locator('#d-mid').fill('30')
assert.match(await page.locator('#strips').innerText(),/570\.00.*待核/);
await page.locator('#d-tip').selectOption('included')
assert.ok(!(await page.locator('#strips').innerText()).includes('570'))
await page.locator('#d-state').selectOption('AK')
await page.locator('#d-place').fill('Juneau')
assert.match(await page.locator('#localD').innerText(),/Glacier/)
await page.locator('#d-upper').fill('21')
assert.ok(await page.locator('#downD').isDisabled())
page.once('dialog',d=>d.accept());await page.locator('#sampleD').click();
await page.locator('nav [href="#screen"]').click();
const offer=page.frames()[1];
page.once('dialog',d=>d.accept());
await offer.locator('#useForPlan').click();
await page.locator('#d-rate').waitFor();
for(const [k,v] of Object.entries({state:'',rent:'',lower:'24',mid:'32',upper:'40',rate:'16.50',deposit:'180.00',cash:'',sponsor:'unknown'})){
 assert.equal(await page.locator('#d-'+k).inputValue(),v);
}
assert.match(await page.locator('#badgeD').innerText(),/虚构/);
await page.locator('nav [href="#screen"]').click();
await offer.locator('#clear').click();
await offer.locator('#src').fill('Work location: Juneau, AK\nHourly wage: $14.25\nGuaranteed hours per week: 30\nHousing: $100/week');
page.once('dialog',d=>d.accept());
await offer.locator('#useForPlan').click();
await page.locator('#d-rate').waitFor();
for(const [k,v] of Object.entries({state:'AK',place:'Juneau',rent:'100.00',lower:'',mid:'30',upper:'',rate:'14.25',deposit:'',basis:'minimum'}))assert.equal(await page.locator('#d-'+k).inputValue(),v);
page.once('dialog',d=>d.accept());await page.locator('#sampleD').click();
await page.locator('nav [href="#openLibrary"]').click();
await page.locator('#match').fill('Juneau');assert(await page.locator('[data-link="towns"]').isVisible());
await page.locator('#match').fill('');
await page.locator('[data-link="budget"]').click();
const budget=page.frames()[3],pay=page.frames()[4];
await budget.locator('#report').waitFor({state:'visible',timeout:4000});
assert((await budget.locator('#report').textContent()).includes('53.36'));
let download=page.waitForEvent('download',{timeout:4000}); await budget.locator('#save').click();const d=await download;await d.saveAs('trial/site-offers.json');
const output=JSON.parse(execFileSync('python3',['swt-fieldbook/scripts/money.py','plan','trial/site-offers.json']));
for(let [i,key] of ['低','中','高'].entries()){await budget.locator('[data-mode="'+i+'"]').click();
let t=await budget.locator('#report').textContent();for(let s of ['A','B'])assert(t.replaceAll(',','').includes(output[key][s].最终净结余.replace('-','')));}
await budget.locator('#A_hourly_rate').fill('');assert(await budget.locator('#save').isDisabled());
await page.locator('nav a[href="#paycheck"]').click();assert((await pay.locator('#deltaH').innerText()).includes('2'));assert((await pay.locator('#deltaP').innerText()).includes('20'));await pay.locator('#clear').click();assert((await pay.locator('#deltaP').innerText()).includes('待补'));
await page.evaluate(()=>location.hash="story");
const story=page.frames()[5];
await story.locator('#year').waitFor({state:'visible',timeout:3000});
for(let [i,t] of Object.entries({year:"2024",when:"第二周",source:"虚构观察",topic:"打卡",text:"示例，第二周有 23 小时。",thought:"希望留好记录。"}))await story.locator('#'+i).fill(t);
await story.locator('#kind').selectOption('回忆');
let down=page.waitForEvent('download',{timeout:3000});await story.locator('[type="submit"]').click();await (await down).saveAs('trial/site-story.json');
let trial=JSON.parse(execFileSync('python3',['swt-fieldbook/scripts/journal.py','--book',tmp+'/site.sqlite','add','trial/site-story.json']));assert.equal(trial.新增,2);
await page.evaluate(()=>location.hash="choose");
await page.locator('#busAnswer').waitFor({state:'visible',timeout:3000});assert.match(await page.locator('#busAnswer').innerText(),/还有 3 分钟/);
await page.locator('#delayMin').fill('16');assert.match(await page.locator('#busAnswer').innerText(),/晚于发车 3/);
await page.evaluate(()=>location.hash="prepare");
await page.locator('#dateAnswer').waitFor({state:'visible',timeout:3000});assert.match(await page.locator('#dateAnswer').innerText(),/66 个日历日/);
await page.setViewportSize({width:375,height:810});
for(const key of await page.locator('[data-link]').evaluateAll(items=>items.map(i=>i.dataset.link))){
await page.evaluate(key=>location.hash=key,key);await page.locator('[data-art="'+key+'"]').waitFor({state:'visible',timeout:3000});await widthTest(page);
if(key==='screen')await widthTest(page.frames()[1]);if(key==='conversation')await widthTest(page.frames()[2]);
if(['budget','paycheck','story'].includes(key))await widthTest(key==='budget'?budget:key==='paycheck'?pay:story);
}
await page.locator('nav a[href="#home"]').click();await widthTest(page);await page.screenshot({path:'trial/bookm.png'});
}
}
console.log('error list',err);assert.equal(err.length,0)
}finally{await b.close()}
