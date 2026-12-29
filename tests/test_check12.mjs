// Run with node tests/test_check12.mjs from the repository root.
import {chromium} from 'playwright-core';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';

const browser=await chromium.launch({headless:true,executablePath:process.env.CHROME_BIN||undefined,
  channel:process.env.CHROME_BIN?undefined:'chrome'});
try{
  const page=await browser.newPage({offline:true});
  const issues=[];
  page.setDefaultTimeout(4000);
  page.on('pageerror',e=>issues.push(e.message));
  page.on('request',q=>{if(!q.url().startsWith('file:')) issues.push(q.url())});
  await page.addInitScript(()=>Object.defineProperty(navigator,'clipboard',{value:{writeText:async text=>{window.copied=text}}}));
  await page.goto(pathToFileURL('swt-fieldbook/assets/check.html').href);
  const get=id=>page.locator('#'+id), fill=(id,value)=>get(id).fill(String(value)), text=id=>get(id).innerText();
  const rows=()=>get('pay').locator('tbody tr').evaluateAll(rs=>rs.map(tr=>Array.from(tr.cells,c=>c.textContent)));
  assert.equal(await get('wage').inputValue(),'');
  assert.equal(await get('pay').isVisible(),false);
  await page.locator('summary').click();
  await get('copy').click();
  assert.equal(await page.evaluate(()=>window.copied),readFileSync('swt-fieldbook/assets/chat.txt','utf8'));
  await get('demo').click();
  assert.deepEqual(await rows(),[
    ['24 h','$384.00','$4,608.00','$2,928.00'],
    ['32 h','$512.00','$6,144.00','$4,464.00'],
    ['44 h','$736.00','$8,832.00','$7,152.00']
  ]);
  assert.match(await text('cash'),/\$810.00/);
  assert.match(await text('gap'),/少算 \$384.00/);
  await fill('ai',8832);
  assert.match(await text('gap'),/金额一致/);
  await fill('parts','560 560');
  assert.match(await text('messages'),/总租相差 \$560.00/);
  assert.match(await text('messages'),/已填 2 期/);
  assert.equal((await rows())[2][3],'待核');
  await fill('parts','840 840');
  assert.equal((await rows())[2][3],'待核');
  await fill('parts','500 500 680');
  await fill('early',2);
  assert.match(await text('cash'),/\$1,250.00/);
  await fill('refund',300);
  assert.match(await text('messages'),/超过押金/);
  await fill('ot','');
  assert.equal((await rows())[2][2],'待核');
  await fill('threshold','');
  assert.match(await text('formula'),/不含任何加班/);
  assert.equal((await rows())[2][2],'$8,448.00');
  await get('reset').click();
  assert.equal(await get('pay').isVisible(),false);
  await fill('wage',15);
  await fill('hours','0 24 32');
  await fill('weeks',12);
  await fill('minimum',14);
  await fill('rent',180);
  assert.deepEqual((await rows())[2],['32 h','$480.00','$5,760.00','$3,240.00']);
  await fill('stay',17);
  assert.equal((await rows())[2][3],'$2,700.00');
  await fill('minimum','0.5');
  assert.equal((await rows())[2][3],'待核');
  await fill('hours','32 169');
  assert.equal(await get('pay').isVisible(),false);
  await get('demo').click();
  for(const width of [320,390,768,900,1280]){
    await page.setViewportSize({width,height:810});
    assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth+1),'overflow at '+width);
  }
  await page.emulateMedia({media:'print'});
  assert.equal(await get('inputs').isVisible(),false);
  assert.equal(await get('pay').isVisible(),true);
  assert.ok((await page.pdf({format:'A4'})).length>5000);
  assert.deepEqual(issues,[]);
  console.log('SWT 12.0 offline cross-check passed');
}finally{await browser.close()}
