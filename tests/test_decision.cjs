'use strict';

// Run with node --test tests/test_decision.cjs. Fictional inputs in USD, outputs in cents.
const test = require('node:test');
const assert = require('node:assert/strict');
const assess = require('../web/decision.js');

const offer = Object.freeze({
  state: 'MD', place: 'Example Bay', role: 'Cashier', season: '2027 夏', goal: 'save',
  housing: 'yes', transit: 'yes', sponsor: 'yes', basis: 'expected',
  commute: 20, limit: 30, talk: 'frequent', tip: 'no',
  lower: 22, mid: 30, upper: 40, rate: 16, weeks: 10, pct: 12.5,
  rent: 125, cost: 75, fee: 1500, trip: 300, deposit: 200, returnAmt: 150,
  cash: 2300, bridge: 3, target: 500
});
const run = changes => assess({ ...offer, ...changes });
const row = (result, key = 'mid') => result.scenarios.find(s => s.key === key);
const text = items => items.join('\n');

test('三档使用税前周薪和全季净结余，押金与退回各记一次', () => {
  // Fixed costs = 10 × (125 + 75) + 1500 + 300 + 200 − 150 = $3850.
  const result = assess(offer);
  assert.deepEqual(result.scenarios.map(s => [s.key, s.gross, s.net]), [
    ['lower', 35200, -77000], ['mid', 48000, 35000], ['upper', 64000, 175000]
  ]);
  assert.equal(row(run({ returnAmt: 0 })).net, 20000);
  assert.equal(row(run({ returnAmt: 200 })).net, 40000);
  assert.equal(result.gap, 0);
  assert.deepEqual(result.unknown, []);
});

test('攒钱目标给出差额与工时、扣项追问', () => {
  const r = run({ goal: 'save' });
  assert.match(r.questions[0], /deductions/i);
  assert.equal(r.shortfall, -15000);
  assert.match(text(r.opportunities), /150\.00/);
  assert.equal(run({ target: 350 }).shortfall, 0);
  assert.equal(run({ target: 300 }).shortfall, 5000);
});

test('口语目标区分频繁、稀少和未知的交流机会', () => {
  const english = talk => run({ goal: 'english', talk });
  assert.match(english('frequent').questions[0], /English/);
  assert.match(text(english('frequent').opportunities), /交流/);
  assert.match(text(english('rare').opportunities), /交流少|落差/);
  assert.match(text(english('unknown').unknown), /英语|对话/);
  assert.deepEqual(english('rare').scenarios, run({}).scenarios);
});

test('生活目标换算五天往返时间，通勤上限只在超出时触发', () => {
  const life = commute => run({ goal: 'life', commute });
  assert.match(life(30).questions[0], /days off|groceries/i);
  assert.match(text(life(30).opportunities), /5\.0 小时/);
  assert.deepEqual(life(30).blocks, []);
  assert.match(text(life(31).blocks), /通勤/);
  assert.match(text(life(null).unknown), /通勤/);
  assert.match(text(life(0).opportunities), /0\.0 小时/);
});

test('风险目标对低档亏损提示，其他目标不改变数字', () => {
  const risk = run({ goal: 'risk' });
  assert.match(risk.questions[0], /payday/i);
  assert.match(text(risk.blocks), /低工时/);
  assert.deepEqual(run({ goal: 'risk', lower: 28 }).blocks, []);
  for (const goal of ['english', 'save', 'life']) {
    const r = run({ goal });
    assert.deepEqual(r.scenarios, risk.scenarios);
    assert.doesNotMatch(text(r.blocks), /低工时/);
  }
});

test('周转资金与全季净余独立，首薪前不抵扣期末退款', () => {
  const r = run({ cash: 2100.50 });
  assert.equal(r.gap, 19950);
  assert.match(text(r.blocks), /199\.50/);
  assert.equal(run({ cash: 2100.50, returnAmt: 0 }).gap, r.gap);
  assert.equal(run({ cash: 5000 }).gap, 0);
  assert.deepEqual(r.scenarios, run({ cash: 0 }).scenarios);
  assert.equal(run({ bridge: 0, cash: 0 }).gap, 170000);
});

test('敏感性可由实际更改工时与住房费用复核', () => {
  const r = run({});
  assert.equal(r.impact, 14000);
  assert.equal(row(run({ mid: 31 })).net - row(r).net, r.impact);
  assert.equal(row(run({ rent: 126 })).net - row(r).net, -1000);
  assert.equal(r.maximumRent, 11000);
  assert.equal(run({ rent: 110 }).shortfall, 0);
  assert.equal(run({ rent: 110.01 }).shortfall, -10);
  assert.equal(run({ target: 500.01 }).maximumRent, 10999);
});

test('目标工时向上取至百分之一小时，最高工时不够才预警', () => {
  const r = run({});
  assert.equal(r.targetH, 31.08);
  assert.ok(run({ mid: 31.08 }).shortfall >= 0);
  assert.ok(run({ mid: 31.07 }).shortfall < 0);
  assert.match(text(run({ upper: 31 }).blocks), /达不到/);
  assert.deepEqual(run({ upper: 32 }).blocks, []);
  assert.equal(run({ target: null }).targetH, 27.5);
  assert.equal(run({ target: null }).maximumRent, null);
});

test('少一个有薪周和不退押金同时发生，原有生活支出继续计入', () => {
  const r = run({});
  assert.equal(r.shock, -22000);
  assert.match(text(r.opportunities), /押金/);
  assert.equal(run({ returnAmt: 0 }).shock, r.shock);
  assert.equal(run({ deposit: 0, returnAmt: 0 }).shock, -2000);
});

test('书面下限、预计工时与无依据工时分开提示', () => {
  assert.match(text(run({ basis: 'minimum' }).opportunities), /下限/);
  assert.match(text(run({ basis: 'expected' }).questions), /minimum/i);
  assert.match(text(run({ basis: 'oral' }).unknown), /书面依据/);
});

test('住房、交通和 Sponsor 明确否定与尚未核实分开处理', () => {
  for (const key of ['housing', 'transit', 'sponsor']) {
    const missing = run({ [key]: 'unknown' });
    const blocked = run({ [key]: 'no' });
    assert.ok(missing.unknown.length > 0);
    assert.deepEqual(missing.blocks, []);
    assert.ok(blocked.blocks.length > 0);
    assert.notEqual(blocked.title, missing.title);
  }
});

test('小费未拆、基础时薪空缺时不估工资，但可算已知支出缺口', () => {
  for (const patch of [{ tip: 'included' }, { rate: null }]) {
    const r = run({ ...patch, cash: 2000 });
    assert.deepEqual(r.scenarios, []);
    assert.equal(r.targetH, null);
    assert.equal(r.gap, 30000);
    assert.ok(r.unknown.length);
  }
});

test('留空与确认零金额不同，缺全季成本时仅保留税前工资', () => {
  for (const key of ['pct', 'rent', 'cost', 'fee', 'trip', 'deposit', 'returnAmt', 'weeks']) {
    const r = run({ [key]: null });
    assert.equal(row(r).gross, 48000);
    assert.equal(row(r).net, null);
    assert.equal(r.targetH, null);
    assert.equal(r.maximumRent, null);
    assert.ok(r.unknown.length > 0);
  }
  assert.equal(row(run({ pct: 0, returnAmt: 0 })).net, 80000);
  assert.equal(row(run({ lower: 0 }), 'lower').net, -385000);
});

test('工时只展示已知档位，缺现金或周费次数不推算缺口', () => {
  const r = run({ mid: null, upper: null });
  assert.deepEqual(r.scenarios.map(x => x.key), ['lower']);
  assert.equal(r.maximumRent, null);
  assert.equal(r.impact == null, true);
  for (const key of ['cash', 'bridge']) {
    const missing = run({ [key]: null });
    assert.equal(missing.gap == null, true);
    assert.equal(row(missing).net, 35000);
  }
  const blank = assess({ place: '', state: '' });
  assert.deepEqual(blank.scenarios, []);
  assert.ok(blank.unknown.length > 0);
  assert.equal(blank.targetH, null);
});

// Use decimal fixtures at exact half-cent boundaries to keep currency arithmetic reproducible.
const centsCase = {
  rate: 15.01, weeks: 10, lower: 20, mid: 25, upper: 25, target: 0,
  rent: 0, cost: 0, fee: 0, trip: 0, deposit: 0, returnAmt: 0
};

test('整季到手工资恰为半美分时向上取整', () => {
  // 15.01 × 25 × 14 × 0.85 = 4465.475
  assert.equal(row(run({ ...centsCase, weeks: 14, pct: 15 })).net, 446548);
});

test('压力情景按实际有薪周数一次取整', () => {
  // 15.01 × 25 × 9 × 0.90 = 3039.525
  assert.equal(run({ ...centsCase, pct: 10 }).shock, 303953);
});

test('最高工时净结余达到目标时，结论不得反向提示不达标', () => {
  const r = run({ ...centsCase, pct: 11, target: 3339.73 });
  assert.equal(row(r, 'upper').net, 333973);
  assert.equal(r.shortfall, 0);
  assert.doesNotMatch(text(r.blocks), /达不到/);
});

test('岗位、工作季或地点未填时提醒核实，不从州名推算工资', () => {
  for (const field of ['state', 'place', 'role', 'season']) {
    const r = run({ [field]: '' });
    assert.ok(r.unknown.length > 0);
    assert.deepEqual(r.scenarios, run({}).scenarios);
  }
  assert.deepEqual(run({ state: 'AK' }).scenarios, run({}).scenarios);
});

test('单列小费不加到基础收入，口径未明确时提示核实', () => {
  assert.deepEqual(run({ tip: 'extra' }).scenarios, run({}).scenarios);
  assert.match(text(run({ tip: 'unknown' }).unknown), /小费|时薪/);
});

test('工资代扣与生活费预付分别计算，空白不视为零',()=>{
 const x={rent:140,fee:2500,cash:2500,deposit:0,returnAmt:0,bridge:2,cost:125};
 assert.equal(run({...x,rentBridge:2}).gap,53000);
 assert.equal(run({...x,rentBridge:0}).gap,25000);
 assert.equal(run({...x,rentBridge:null}).gap,undefined);
 assert.equal(row(run({...x,rentBridge:2})).net,row(run({...x,rentBridge:0})).net);
});
