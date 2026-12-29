"""Conditional fixed-rent arithmetic. Never treat a season quote as a recurring bill."""
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal as D

import money
import stress


def _amount(x):
    if type(x) in (int, float, D):
        v = D(str(x))
        if v.is_finite() and 0 <= v <= 1000000 and v == money.cents(v):
            return v
    return None


def _date(x):
    try:
        return date.fromisoformat(x)
    except (TypeError, ValueError):
        return None


def _dates(f, windows, override, arrival):
    # A range is only a sensitivity. Never take extrema across individual cohorts.
    pairs = [(p['start'], p['end']) for p in windows or []]
    if not pairs:
        if f.get('start') or f.get('end'):
            pairs = [(f.get('start'), f.get('end'))]
        else:
            pairs = [(f.get('latestStart'), f.get('earliestEnd')),
                     (f.get('earliestStart'), f.get('latestEnd'))]
    weeks = []
    start = _date(arrival)
    for left, right in pairs:
        a, b = _date(left), _date(right)
        if a and b and (not arrival or start == a or not windows):
            w = ((b-a).days+1)//7
            if 0 < w <= 52 and w not in weeks:
                weeks.append(w)
                if not arrival and not start:
                    start = a
    if not start and not arrival and not windows:
        start = _date(f.get('start') or f.get('latestStart'))
    return ([override] if override else weeks), start


def _schedule(opt, start, rent, deposit, due):
    if not opt.get('complete') or _amount(opt.get('total')) != rent:
        return
    if opt.get('deposit') is not None and _amount(opt['deposit']) != deposit:
        return
    def day(s):
        if s == 'arrival':
            return start
        if isinstance(s, str) and len(s) == 5:
            possible = [_date(f'{year}-{s}') for year in (start.year-1, start.year, start.year+1)]
            matches = [a for a in possible if a and -120 <= (a-start).days <= 180]
            return matches[0] if len(matches) == 1 else None
        return _date(s)
    bills = defaultdict(lambda: [D(0), D(0)])
    for p in opt.get('payments', []):
        a, amount = day(p.get('due')), _amount(p.get('amount'))
        if not a or abs((a-start).days) > 730 or amount is None:
            return
        bills[a][0] += amount
    if sum(v[0] for v in bills.values()) != rent:
        return
    if deposit:
        a = day(opt.get('depositDue') or due)
        if not a or abs((a-start).days) > 730:
            return
        bills[a][1] = deposit
    return [dict(date=a.isoformat(), rent=r, deposit=d, total=r+d)
            for a, (r, d) in sorted(bills.items())]


def _flow(index, bills, start, wages, period, first, weekly, upfront, exit_cost, pct, d):
    """Day one is arrival. Pay expenses before credits. Round cumulative amounts."""
    expenses, credits = defaultdict(D), defaultdict(D)
    for bill in bills:
        expenses[(_date(bill['date'])-start).days+1] += bill['total']
    days = len(wages)*7
    expenses[min(1, min(expenses, default=1))] += d['upfront'] or 0
    expenses[1] += upfront
    expenses[days] += exit_cost
    for t in range(1, days+1):
        expenses[t] += money.cents(weekly*t/7)-money.cents(weekly*(t-1)/7)
    paid = D(0)
    payroll = []
    for offset in range(0, len(wages), period):
        accrued = money.cents(money.cents(sum(wages[:offset+period]))*(1-pct/100))
        credits[first+offset*7] += accrued-paid
        payroll.append(dict(date=(start+timedelta(days=first+offset*7-1)).isoformat(),
                            first=offset+1,last=min(len(wages),offset+period),amount=accrued-paid))
        paid = accrued
    first_paid = next((t for t,v in credits.items() if v), None)
    if d['refundDay'] and d['refund']:
        credits[d['refundDay']] += d['refund']
    def iso(t):
        return (start+timedelta(days=t-1)).isoformat()
    need = peak = before = D(0)
    peak_day = 1
    for t in sorted(expenses.keys() | credits.keys()):
        need += expenses[t]
        if need > peak:
            peak, peak_day = need, t
        if first_paid is None or t <= first_paid:
            before = peak
        need -= credits[t]
    return dict(option=index, start=str(start), weeks=len(wages), firstDay=first,
                firstDate=iso(first_paid) if first_paid else None, payments=bills,payroll=payroll,
                beforeFirst=before if first_paid else None, peak=peak, peakDate=iso(peak_day),
                gap=max(peak-d['cash'], D(0)) if d['cash'] is not None else None)


def analyze(lease, fields, data, food=None, terms=None, windows=None):
    lines = {1:[], 9:[], 10:[], 13:[]}
    rows, flows = [], []
    out = dict(rows=rows, flows=flows, lines=lines)
    rent = _amount(lease.get('total'))
    if lease.get('mode') != 'season' or rent is None:
        return out
    raw = {**fields, **data}
    if raw.get('gear') is None:
        gear = {_amount(t.get('value')) for t in terms or []
                if t.get('key') == 'gear' and t.get('op') == '=' and t.get('unit') == 'USD'}
        if len(gear) == 1:
            raw['gear'] = gear.pop()
        elif not gear:
            raw['gear'] = fields.get('uniform')
    # A generic deposit field may have come from another room's duplicate form.
    options = lease.get('options') or []
    deposits = {_amount(o.get('deposit')) for o in options if 'deposit' in o}
    ambiguous = len(deposits) > 1 or any(x.get('code') == 'lease_deposit'
                                          for x in lease.get('issues', []))
    mismatch = (raw.get('deposit') is not None and lease.get('deposit') is not None
                and _amount(raw['deposit']) != _amount(lease['deposit']))
    if mismatch:
        lines[1].append('输入押金与租约不一致，请先确认本人房源。暂不计算垫资峰值。')
        raw['deposit'] = raw['refund'] = None
    elif ambiguous:
        raw['deposit'] = raw['refund'] = None
        lines[9].append('押金金额未统一，余额按押金全退对比。各房源按本方案押金测算垫资。')
    elif lease.get('deposit') is not None:
        raw['deposit'] = lease['deposit']
    d = stress._normalize(raw, [])
    weeks, start = _dates(fields, windows, d['weeks'], data.get('arrivalDate'))
    pct = d['pct'] if d['pct'] is not None else D(10)
    meal = d['food'] if d['food'] is not None else _amount(food)
    hours = list(dict.fromkeys(x for x in (d['hours'],d['hoursLow'],d['hoursHigh']) if x is not None))
    out.update(pct=pct, weeklyFood=meal, gear=d['gear'], weeks=weeks, hours=hours)
    trained = d['trainingWeeks'] or 0
    if (not weeks or not hours or not d['rate'] or (trained and d['trainingHours'] is None)
            or (raw.get('trainingWeeks') and not trained) or (weeks and trained > max(weeks))):
        lines[9].append('待核实工期、基础时薪及有薪工时。条件余额 = 工资减整季租金、餐费和其他实付成本。')
        return stress._numbers(out)
    weekly = sum((v or 0 for v in (meal, d['transport'], d['other'])), D(0))
    entry = (d['arrival'] or 0)+(d['gear'] or 0)
    leave = (d['departure'] or 0)+(d['travel'] or 0)
    deposit = d['deposit']
    parts = lease.get('depositTerms') or {}
    cap = _amount(parts.get('refundCap'))
    if cap is None or deposit != _amount(parts.get('total')):
        cap = deposit
    returned = d['refund'] if d['refund'] is not None else cap
    held = deposit-returned if deposit is not None and returned is not None else D(0)
    basis = '输入周数' if d['weeks'] else '按日期窗含首尾日取整周，尾数天收支未计'
    train_rate = _amount(fields.get('trainingRate'))
    if train_rate is None:
        train_rate = d['rate']
    if trained:
        lines[9].append(f"其中前 {trained} 周按培训每周 {d['trainingHours']:g} 小时、每小时 ${train_rate:.2f} 计算。")
    elif d['trainingWeeks'] is None:
        lines[9].append('假设各周工时相同，未单列培训、停工和无薪等候。')
    refund = f'已扣未退押金 ${held:.2f}' if d['refund'] is not None else '若押金全退'
    if deposit is None or parts.get('conflict'):
        refund = '未扣尚待核实的押金损失'
    elif d['refund'] is None and held:
        refund = f'若按可退上限退回，已扣不退金额 ${held:.2f}'
    method='每周超 40 小时部分按 1.5 倍，不加小费' if d['applyWeeklyOT'] else '仅作直薪对照，未加小费或加班溢价'
    lines[9].append(f'{basis}，{method}，{refund}。预扣 {pct:g}% 仅模拟，不代表个人税负或最终净额。')
    if cap and d['refund'] is None:
        lines[9].append(f'如果押金完全不退，以下各档余额再减 ${cap:,.2f}。')
    if meal is not None:
        kind = '输入餐费' if d['food'] is not None else '县级参考餐费，非个人账单'
        lines[9].append(f'{kind} ${meal:.2f}/周。')
    if d['gear'] is not None:
        lines[9].append(f'装备按一次 ${d["gear"]:.2f} 计。')
    missing = [stress.LABELS[k] for k in ('food','transport','gear','other','upfront','arrival','departure','travel','deposit')
               if d[k] is None and not (k == 'food' and meal is not None)]
    if missing:
        lines[9].append('未计或待核实项目有'+'、'.join(missing)+'。余额与垫资均仅覆盖已列项目。')
    wages = None
    for w in weeks:
        if trained > w:
            lines[9].append(f'{w} 周短于培训期，跳过该档。')
            continue
        for h in hours:
            training = [stress.week_pay(train_rate,d['trainingHours'],d['applyWeeklyOT'])]*trained if trained else []
            earnings = training+[stress.week_pay(d['rate'],h,d['applyWeeklyOT'])]*(w-trained)
            if wages is None:
                wages = earnings
            gross = money.cents(sum(earnings))
            cost = rent+weekly*w+entry+leave+(d['upfront'] or 0)+held
            simulated = money.cents(gross*(1-pct/100))-cost
            rows.append(dict(weeks=w, hours=h, gross=gross, rent=rent, gear=d['gear'],
                             food=meal*w if meal is not None else None, remaining=gross-cost, simulated=simulated))
    period = d['payPeriod']
    if wages and start and 1902 < start.year < 9994 and period and not mismatch:
        for i, opt in enumerate(options, 1):
            dep = _amount(opt.get('deposit')) if ambiguous else deposit
            bills = None if dep is None else _schedule(opt, start, rent, dep, lease.get('depositDue'))
            if not bills:
                lines[10].append(f'方案 {i} 付款日期、押金或合计待核，不预测峰值。')
                continue
            for first in ([d['firstPayDay']] if d['firstPayDay'] else [7,14,21]):
                if first < min(period,len(wages))*7:
                    continue
                flow = _flow(i,bills,start,wages,period,first,weekly,entry,leave,pct,d)
                flows.append(flow)
    if flows:
        lo, hi = min(x['peak'] for x in flows), max(x['peak'] for x in flows)
        span = f'${lo:,.2f}' if lo == hi else f'${lo:,.2f}–${hi:,.2f}'
        lines[1].append(f'按下列分期与首薪情景，已列项目最高需备 {span}。另留未计费用和应急金。')
        if d['cash'] is not None:
            gap = max(x['gap'] for x in flows)
            lines[10].append(f"计入可用现金 ${d['cash']:,.2f} 后，已列项目最大缺口 ${gap:,.2f}。")
        if d['upfront']:
            lines[10].append('假设项目费及机票在首笔支出时一并付清。')
        first_days = '、'.join(str(day) for day in sorted({x['firstDay'] for x in flows}))
        lines[10].insert(0, f'示例以 {start} 为抵达及开工第 1 天，{len(wages)} 周、常规每周 {hours[0]:g} 小时。'
                         f'第 {first_days} 天首次计划发薪，每次结算 {period} 周，末期按余下周数。详见第 13 项。')
        lines[13].append('租金按各期日期支付，缺年份按邻近季节推算。周支出逐日平摊，同日先支后收，未给退款日不提前抵押金。')
        if any(x['peak'] > x['beforeFirst'] for x in flows if x['beforeFirst'] is not None):
            lines[13].append('有情景在首薪后才达到垫资峰值。收到第一笔工资也要先留足下一期房租。')
    elif not mismatch:
        lines[10].append('缺可核对的到达日、付款表、押金或发薪周期，暂不报垫资峰值。')
    lines[13].append('请书面确认各期到期日、首笔工资覆盖天数、退押时间，以及晚到或提前离岗是否仍需付清余款。')
    return stress._numbers(out)
