"""SWT offer sensitivities. Monetary outputs in USD. Never infer personal costs from a listing."""
from decimal import Decimal as D, ROUND_FLOOR

import money


LABELS = {
    'rate': '基础时薪', 'hours': '常规周工时', 'hoursLow': '原件低档工时', 'hoursHigh': '原件高档工时',
    'low': '低档工时', 'high': '高档工时', 'weekly': '周薪栏', 'weeks': '在岗周数',
    'trainingWeeks': '单列培训周数', 'trainingHours': '培训周工时',
    'rent': '个人周租', 'minRentWeeks': '最短计租周数', 'food': '每周餐费', 'transport': '每周通勤',
    'other': '每周杂费', 'upfront': '项目费及机票', 'arrival': '到达交通', 'gear': '装备费',
    'departure': '离开交通', 'travel': '额外旅行费', 'pct': '预扣比例', 'deposit': '押金',
    'refund': '预计退押金', 'refundDay': '押金到账日', 'firstPayDay': '首次计划发薪日',
    'payPeriod': '发薪周期', 'cash': '交费前可用现金', 'target': '净结余目标',
}
INTEGER_MAX = {'weeks':52, 'trainingWeeks':52, 'minRentWeeks':52, 'firstPayDay':730,
               'refundDay':1460, 'payPeriod':52}
HOURS = {'hours','trainingHours','hoursLow','hoursHigh','low','high'}
COSTS = ('rent','food','transport','other','upfront','arrival','gear','departure','travel','deposit','refund')
REQUIRED = ('rate','hours','weeks','trainingWeeks','pct') + COSTS


def contract_overtime(raw, data, pay):
    """Restrict the quoted-rate model to unambiguous 40h/1.5x clauses.

    Assignment, floor, date and tip decisions still belong to the dated model.
    Never infer paid overtime from merely seeing a rate or a busy week.
    """
    facts=raw.get('contractFacts') or {}
    f=raw['fields']
    rate=data.get('rate')
    quoted=f.get('overtimeRate')
    return bool(rate and facts.get('overtimeThreshold')==40 and facts.get('overtimeMultiplier')==1.5
                and data.get('tips') is False and f.get('overtimeAvailable') is not False
                and not raw.get('assignmentBasis')
                and not any(i['code'] in ('ot_conflict','tips_included','tip_mixed','tip_conflict')
                            for i in pay['warnings'])
                and (quoted is None or D(str(quoted))==money.cents(D(str(rate))*D('1.5'))))


def week_pay(rate, hours, apply=False):
    """Single fixed-rate workweek, rounding base and premium as pay_calendar does."""
    h,rate = D(str(hours)), D(str(rate))
    if not apply:
        return rate*h
    return money.cents(rate*h)+money.cents(rate*max(h-40,D(0))/2)


def _normalize(data, notes):
    d = dict(applyWeeklyOT=data.get('applyWeeklyOT') is True)
    for key, label in dict(LABELS,seasonRent='整季租金').items():
        x = data.get(key)
        d[key] = None
        if x is None:
            continue
        try:
            if type(x) not in (int, float, D):
                raise ValueError
            n = D(str(x))
            limit = INTEGER_MAX.get(key, 168 if key in HOURS else 1_000_000)
            if not n.is_finite() or not 0 <= n <= limit or n != money.cents(n):
                raise ValueError
            if key in INTEGER_MAX:
                if n != int(n) or (not n and key not in ('trainingWeeks','minRentWeeks')):
                    raise ValueError
                n = int(n)
            if (key == 'rate' and n == 0) or (key == 'pct' and n >= 100):
                raise ValueError
            d[key] = n
        except (ArithmeticError, ValueError):
            notes.append(label+'无效，未用于计算。')
    d['rentTiming'] = data.get('rentTiming') if data.get('rentTiming') in ('weekly','payroll') else None
    if data.get('tips') == 'included':
        d['rate'] = None
        notes.append('含未拆分小费的报价不作基础时薪。')
    if d['deposit'] == 0 and data.get('refund') is None:
        d['refund'] = D(0)
    if d['refund'] is not None and d['deposit'] is not None and d['refund'] > d['deposit']:
        d['refund'] = None
        notes.append('预计退款大于押金，请核对。')
    if d['trainingWeeks'] and d['weeks'] and d['trainingWeeks'] > d['weeks']:
        d['trainingWeeks'] = None
        notes.append('培训周数超过在岗周数，请核对。')
    if data.get('seasonRent') is not None:
        if d['seasonRent'] is None or data.get('rent') is not None:
            d['rent'] = d['seasonRent'] = None
            notes.append('整季与逐周计价冲突或金额无效，暂停租金计算。')
        else:
            notes.append('按整季总额只计一次，缩短工期仍按原价演算。延长住宿须另核费用。')
    elif d['minRentWeeks'] is None and data.get('minRentWeeks') is not None:
        d['rent'] = None
        notes.append('最低租期无效，暂不计算租金合计。')
    elif d['minRentWeeks'] is None:
        notes.append('暂以在岗周数计租，若有最低租期或额外入住天数须重算。')
    if d['trainingWeeks']:
        notes.append('培训工时按每个培训周单列，假设培训与常规同薪，后续工时情景不改变培训周。')
    if d['trainingWeeks'] == 0:
        notes.append('未另计培训周，假设所填工时适用于整季。')
    return d


def _available(d, *keys):
    return all(d[k] is not None for k in keys)


def _can_time(d):
    return (d['seasonRent'] is None and _available(d, 'payPeriod', 'firstPayDay', 'rentTiming', 'weeks')
            and d['firstPayDay'] >= 7*min(d['payPeriod'], d['weeks'])
            and (d['refund'] == 0 or d['refundDay'] is not None))


def _cashflow(d, row, off):
    """Use the same cash timing as the detailed budget tool. Unknown cash hides only gaps."""
    trained, weeks, h = d['trainingWeeks'], d['weeks'], d['hours']
    plan = dict(name='SWT', weeks=weeks, hourly_rate=d['rate'], hours=[h]*3,
                deltas=[d['trainingHours']-h for _ in range(trained)] + [0]*(weeks-trained),
                withhold_pct=d['pct'], unpaid_weeks=[trained+1] if off else [],
                rent=d['rent'], min_rent_weeks=row['rentWeeks'], rent_timing=d['rentTiming'],
                food=d['food'], transport=d['transport'], other=d['other'],
                upfront=d['upfront']+d['arrival']+d['gear'], travel=d['departure']+d['travel'],
                deposit=d['deposit'], refund=d['refund'], opening_cash=d['cash'] or 0,
                pay_every_weeks=d['payPeriod'], first_pay_day=d['firstPayDay'])
    if d['refund']:
        plan['refund_day'] = d['refundDay']
    result = money.forecast(money.validate(plan,1),'mid')
    if result['最终净结余'] != row['net']:
        raise ArithmeticError('逐日收支与全季结余不一致，请暂停引用')
    row.update(peak=result['全程需备现金'], back=result['持续回本日'], first=result['首笔工资到账日'])
    if row['first'] is not None:
        row['reserve'] = result['首薪前需备现金']
    if d['cash'] is not None:
        row['peakGap'] = result['全程缺口']
        if row['first'] is not None:
            row['gap'] = result['首薪前缺口']


def _row(d, code, label, off=False, quote=False):
    """Keep evidence levels separate. A projected weekly wage is not a paid-hours record."""
    row = dict.fromkeys(('net','gross','after','reserve','peak','gap','peakGap','first','back',
                         'hours','totalCost','weeklyGross','rentWeeks'))
    w, h, t = d['weeks'], d['hours'], d['trainingWeeks']
    row.update(code=code, label=label, regularHours=None if quote else h, weeks=w)
    if not _available(d,'hours','rate'):
        return row
    weekly = d['weekly'] if quote else week_pay(d['rate'],h,d['applyWeeklyOT'])
    row['weeklyGross'] = money.cents(weekly)
    if not w or t is None or (t and d['trainingHours'] is None):
        return row
    regular = w-t-int(off)
    training = t*d['trainingHours'] if t else D(0)
    if not quote:
        row['hours'] = training + regular*h
    gross = (week_pay(d['rate'],d['trainingHours'],d['applyWeeklyOT'])*t if t else 0) + regular*weekly
    row['gross'] = money.cents(gross)
    if d['pct'] is not None:
        row['after'] = money.cents(gross*(1-d['pct']/100))
    if not _available(d, *COSTS[1:]) or d['rent'] is None and d['seasonRent'] is None:
        return row
    billed = max(w,d['minRentWeeks'] or 0)
    fixed = d['seasonRent'] is not None
    row['rentWeeks'] = None if fixed else billed
    rent = d['seasonRent'] if fixed else billed*d['rent']
    cost = (d['upfront']+d['gear']+d['arrival']+d['departure']+d['travel']+d['deposit']-d['refund']
            + w*(d['food']+d['transport']+d['other']) + rent)
    row['totalCost'] = cost
    if row['after'] is not None:
        row['net'] = row['after'] - cost
        if not quote and _can_time(d) and not (d['applyWeeklyOT'] and (h>40 or t and d['trainingHours']>40)):
            _cashflow(d,row,off)
    return row


def _thresholds(d, base, notes):
    result = dict.fromkeys(('breakEven','targetHours','maxRent','maxUpfront','hourImpact','allWeeksBreakEven'))
    if base['net'] is None:
        return result
    rate = d['rate']*(1-d['pct']/100)
    t, w, cost = d['trainingWeeks'], d['weeks'], base['totalCost']
    result['allWeeksBreakEven'] = money.need_hours(cost,rate*w)
    periods = base['rentWeeks'] or 1
    room = base['net'] + (d['seasonRent'] if d['seasonRent'] is not None else d['rent']*periods)
    if room >= 0:
        result['maxRent'] = (room/periods).quantize(money.CENT,rounding=ROUND_FLOOR)
    else:
        notes.append('即使全季免租，按参考工时仍不能回本。')
    if base['net'] + d['upfront'] >= 0:
        result['maxUpfront'] = base['net'] + d['upfront']
    else:
        notes.append('即使项目费和机票降到零，按参考工时仍不能回本。')
    if t == w:
        notes.append('在岗期全部为培训，无法反推常规周的目标工时。')
        return result
    fixed = t*d['trainingHours']*rate if t else D(0)
    result['hourImpact'] = money.cents(rate*(w-t))
    result['breakEven'] = money.need_hours(cost-fixed,rate*(w-t))
    if d['target'] is not None:
        result['targetHours'] = money.need_hours(cost+d['target']-fixed,rate*(w-t))
    if d['applyWeeklyOT']:
        def threshold(goal,all_weeks=False):
            lo,hi=0,16800
            def enough(n):
                pay=week_pay(d['rate'],D(n)/100,True)
                gross=pay*w if all_weeks else pay*(w-t)+(week_pay(d['rate'],d['trainingHours'],True)*t if t else 0)
                return money.cents(gross*(1-d['pct']/100))>=goal
            if not enough(hi):
                return None
            while lo<hi:
                mid=(lo+hi)//2
                if enough(mid):
                    hi=mid
                else:
                    lo=mid+1
            return D(lo)/100
        result['breakEven']=threshold(cost)
        result['allWeeksBreakEven']=threshold(cost,True)
        if d['target'] is not None:
            result['targetHours']=threshold(cost+d['target'])
        gross_diff=week_pay(d['rate'],d['hours'],True)-week_pay(d['rate'],max(D(0),d['hours']-1),True)
        result['hourImpact']=money.cents(gross_diff*(w-t)*(1-d['pct']/100))
    if d['hoursHigh'] is not None and result['breakEven'] is not None and result['breakEven'] > d['hoursHigh']:
        notes.append('回本所需常规工时已超出材料的预计高档。')
    return result


def _numbers(obj):
    if isinstance(obj,D):
        return float(obj)
    if isinstance(obj,list):
        return [_numbers(item) for item in obj]
    if isinstance(obj,dict):
        return {k:_numbers(v) for k,v in obj.items()}
    return obj


def analyze(data):
    """Flat input; outputs are JSON-compatible. None means unknown, not zero."""
    notes = ['统一基础时薪，仅计主岗，不含小费、加班溢价、二工及退税。预扣只作假设。各情景单独变动，不赋概率。']
    d = _normalize(data,notes)
    if d['applyWeeklyOT']:
        notes[0]='按文件周超 40 小时部分 1.5 倍逐周计薪。无加班承诺，培训暂按同薪。预扣仅演示，小费、二工和退税未计。涉及加班的逐周租金预算暂停直薪流水，请另核到账日。'
    missing = [LABELS[k] for k in REQUIRED if d[k] is None and not (k=='rent' and d['seasonRent'] is not None)]
    if d['trainingWeeks'] and d['trainingHours'] is None:
        missing.append(LABELS['trainingHours'])
    if d['seasonRent'] is not None:
        notes.append('固定租金的付款时点单独核算，见第 6、13 项。')
    elif not _can_time(d):
        notes.append('首薪时间、发薪周期、付款方式或退款日期不全，或首薪早于首个周期结束，暂不输出现金低点。')
    if d['cash'] is None:
        notes.append('未提供可用资金，无法计算相对本人资金的缺口。')
    base = _row(d,'base','参考工时')
    cases = []
    h = d['hours']
    for key,source,sign,title in [('low','hoursLow',-1,'低档'),('high','hoursHigh',1,'高档')]:
        if key == 'high' and h is not None:
            cases.append(base)
        val = d[key] if d[key] is not None else d[source]
        if val is None and h is not None:
            val = min(D(168),max(D(0),h+sign*2))
            title += '（工时敏感性）'
        if val is None or val == h:
            continue
        if h is not None and sign*(val-h)<0:
            notes.append(title+'与参考工时顺序有误，未用于计算。')
            continue
        cases.append(_row(dict(d,hours=val),key,f'{title} {val:g} h/周'))
    if _available(d,'weekly','rate','hours') and d['weekly'] != base['weeklyGross']:
        if data.get('tips') is False:
            notes.append('周薪栏与按工时试算的周薪不一致，另按所列周薪替代常规周收入核算。不能认定实际少付。')
            cases.append(_row(d,'quoted',f"按表列周薪 ${d['weekly']:g}",quote=True))
        else:
            notes.append('表列周薪与基础工资不同，先拆分可能包含的小费或其他收入，未并入结余。')
    if base['gross'] is not None and d['weeks'] > d['trainingWeeks']:
        w,t = d['weeks'], d['trainingWeeks']
        if w-2>t:
            cases.append(_row(dict(d,weeks=w-2),'shorter',f'缩短至 {w-2} 周'))
        if w+2<=17:
            cases.append(_row(dict(d,weeks=w+2),'longer',f'若允许工作 {w+2} 周'))
        if w > 1:
            cases.append(_row(d,'unpaid',f'第 {t+1} 周无薪，照付周费',off=True))
    if base['net'] is not None:
        for key,delta,code,title in [('food',20,'food','每周餐费加 $20'),('transport',20,'transport','每周通勤加 $20'),
                                     ('travel',500,'trip','旅行费加 $500'),('pct',5,'tax','预扣增加 5 个百分点')]:
            if key != 'pct' or d[key]+delta < 100:
                cases.append(_row(dict(d,**{key:d[key]+delta}),code,title))
        if d['refund']:
            cases.append(_row(dict(d,refund=D(0)),'lostDeposit','押金不退'))
        if _can_time(d) and d['firstPayDay']<=723:
            cases.append(_row(dict(d,firstPayDay=d['firstPayDay']+7),'delay','发薪整体推迟 7 天'))
    thresholds = _thresholds(d,base,notes)
    return _numbers(dict(base=base,cases=cases,thresholds=thresholds,missing=missing,notes=notes))
