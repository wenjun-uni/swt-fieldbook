import {chromium} from 'playwright-core';
import fs from 'node:fs';
import {pathToFileURL} from 'node:url';
import assert from 'node:assert/strict';
const browser=await chromium.launch({executablePath:process.env.CHROME_BIN||undefined,channel:process.env.CHROME_BIN?undefined:'chrome',headless:true});
try{
 const page=await browser.newPage({offline:true,acceptDownloads:true,viewport:{width:1280,height:875}});
 const errors=[],requests=[];page.setDefaultTimeout(3800);
 page.on('pageerror',e=>errors.push(e.message));page.on('dialog',d=>d.accept());
 page.on('request',req=>{if(req.url().startsWith('http'))requests.push(req.url())});
 await page.goto(pathToFileURL(process.argv[2]||'swt-fieldbook/assets/index.html').href);
 const by=id=>page.locator('#'+id),text=id=>by(id).innerText(),fill=(id,value)=>by(id).fill(value+''),click=id=>by(id).click();
 fs.mkdirSync('trial',{recursive:true});
 await click('lookupGo');await by('qJobs').waitFor();
 await page.screenshot({path:'trial/records.png'});
 assert.match(await text('qCount'),/^20 /);assert.match(await text('qRent'),/1,159 ± \$85/);assert.match(await text('qFood'),/70.56 \/ \$88.68/);
 await fill('daysRide',5);await fill('ridesDay',2);assert.match(await text('qBus'),/\$20 \/ 周/);
 await click('hasHistory');assert.match(await text('qCount'),/^11 /);await click('hasHistory');
 await fill('qEmployer','Dunes suites');assert.match(await text('qJobs'),/35 h/);assert.match(await text('qCount'),/^2 /);
 await fill('qEmployer','holiday inn');assert.match(await text('qJobs'),/14 周/);
 await click('akExample');assert.match(await text('qCount'),/^6 /);assert.match(await text('qRent'),/1,444 ± \$58/);
 assert.match(await text('qFood'),/128\.4/);assert.match(await text('qBus'),/月票 \$40/);
 await fill('qRole','front');assert.match(await text('qCount'),/^1 /);assert.match(await text('qJobs'),/Aviator Suites/);
 await page.screenshot({path:'trial/juneau.png'});
 await fill('qRole','nomatch');assert.match(await text('qJobs'),/^$/);assert.match(await text('qExplanation'),/没有匹配/);
 await fill('qCity','Ocean City');assert.match(await text('qCount'),/^0 /);assert.match(await text('qRent'),/选择宿舍/);assert.match(await text('qBus'),/未收录/);
 await click('everywhere');assert.match(await text('qCount'),/^259 /);
 await by('rState').selectOption('MD');await by('rCounty').selectOption('24047');assert.match(await text('qRent'),/Worcester/);
 await click('mdExample');
 for(const width of [320,375,768,1280]){
  await page.setViewportSize({width,height:820});
  assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth+1),'overflow '+width);
 }
 assert.ok(await by('useCosts').isDisabled());await fill('foodM',75.40);await fill('busM',20);await fill('otherM',0);
 assert.match(await text('qSum'),/95.4/);await click('useCosts');
 assert.equal(await by('d-cost').inputValue(),'95.4');assert.equal(await by('d-rent').inputValue(),'140');
 await click('sendProfile');const profile=page.frameLocator('[data-art="profile"] iframe');
 await profile.locator('#p-cost').waitFor();
 assert.equal(await profile.locator('#p-cost').inputValue(),'95.4');
 assert.match(await profile.locator('#mode').innerText(),/虚构/);
 await profile.locator('#demo').click();assert.match(await profile.locator('#details').innerText(),/808.00/);
 assert.deepEqual(errors,[]);assert.deepEqual(requests,[]);
 console.log('Local lookup, override, transfer to profile, no network and layout OK.');
}finally{await browser.close()}
