"""Offer evidence and separate, conditional single-workweek examples (USD)."""
import re
from decimal import Decimal, ROUND_HALF_UP

import narrative

NUM = r'(?:\d{1,3},\d{3}|\d{1,5})(?:\.\d{1,3})?(?!\d|[.,]\d)'
USD = r'(?:usd\s*\$?|\$)\s*'
TIP = r'\b(?:tips?|gratuities|gratuity)\b'
UNIT = r'(?:(?:per |each |an? |/)\s*(hours?|hrs?|h|shifts?|days?|weeks?|wks?)|(hourly|daily|weekly))\b'
PRICE = (r'(?:(up to|at least|about|around|approximately|over|between)\s*)?'
         + USD + '(' + NUM + r')(?:(?:\s*(?:-|–|—|to\b|and\b)\s*)(?:' + USD +
         ')?(' + NUM + r')|\s*(\+))?\s*(?:' + UNIT + ')?')
FORWARD = re.compile(TIP + r'(?:\s+(?:can|will|may|are|be|of|from|range|average|averaging|avg\.?|is|earn|estimated|typically)){0,6}\s*[:=]?\s*' + PRICE)
BACK = re.compile(PRICE + r'\s+(?:in |of )?(?:additional |average )?' + TIP)
SCHEDULE = re.compile(r'(?<![\d.])(\d{1,2})(?:\s*(?:-|–|—|to|or)\s*(\d{1,2}))?\s*(shifts?|days?)\s*(?:(?:per |a |each |/)\s*(?:week|wk)|weekly)\b')
OT = re.compile(r'\b(?:overtime|ot)(?: pay)?(?: rate)?(?: is| of| at)?\s*[:=]?\s*' + USD + '(' + NUM + ')')
UNITS = dict(hour='小时', shift='班', week='周', day='天', other='单位待核')
OTHER_ROLE = re.compile(r'\b(?:servers?|bartenders?|cashiers?|housekeepers?|cooks?|other (?:roles?|jobs?|positions?)|managers?|hosts?|drivers?)\b')


def cents(x):
    return float(x.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP))


def usd(x):
    return '$' + f'{cents(x):,.2f}'


def scan(text,role=None):
    found = {k: set() for k in ('possible','pool','included','noTips','variable','tips','noOT','ot','otherOT','otherRole','service')}
    target = {m[0].rstrip('s') for m in OTHER_ROLE.finditer((role or '').lower())}
    def different_job(m):
        before = re.split(r'(?<!\d)\.|\.(?!\d)|[!?;]',body[max(m.start()-100,0):m.start()])[-1]
        after = re.match(r'\s+(?:for|if working as)\s+[^.,;!?]{1,40}',body[m.end():m.end()+60])
        context = before + (after[0] if after else '')
        return any(x[0].rstrip('s') not in target for x in OTHER_ROLE.finditer(context))

    prices, schedules, rates = [], set(), set()
    for page, raw in enumerate(text.lower().split('\f'), 1):
        # A total-pay box does not imply that the separately quoted hourly wage includes tips.
        body = re.sub(r'(?:estimated )?weekly (?:wages?|pay|earnings) including tips\s*:?\s*(?:(?:usd\s*|\$)\s*)?[\d.,]*',
                      ' ', ' '.join(raw.split()))
        body = re.sub(r'(?:\bweekly\b.{0,18}|\bper week\s*|/week\s*)(?:including|with|inclusive of)\s+tips\b|\bprovided with tips\b',' ',body)
        def flag(k, pattern):
            if re.search(pattern, body):
                found[k].add(page)
        flag('pool',r'\b(?:tips?[- ]?(?:pool|out|share|split)|pooled tips?|tips? (?:are )?(?:pooled|shared|split)|share tips)')
        flag('service',r'\b(?:service charge|mandatory gratuity|automatic gratuity)\b')
        body = re.sub(r"\b(?:not including|does not include|not inclusive of|doesn't include) (?=(?:\w+ ){0,2}(?:tips?|gratuities)\b)", "excluding ",body)
        flag('included',r'\b(?:includ(?:es?|ing)|inclusive of|with) (?:\w+ ){0,2}(?:tips|gratuities)\b|\btips (?:are )?included\b')
        flag('noTips',r'\b(?:non[- ]tipped|no tips?(?! (?:are )?guaranteed)|tips? (?:are )?not (?:accepted|allowed|permitted)|tips?:\s*no\b)')
        flag('possible',r'\b(?:(?:can|may|might|will|could) (?:also )?(?:earn|get|receive|accept|keep) (?:some |occasional |additional )?tips|(?:is|are) (?:a )?tipped (?:position|job))\b')
        flag('variable',r'\b(?:tips? (?:are |is )?not guaranteed|no guaranteed tips|no (?:set |specific )?amount of tips|no guarantee of tips|tips vary|tips can vary)\b')
        flag('tips',r'\b(?:tips|gratuities|tipped employees)\b')
        flag('noOT',r'\b(?:no overtime(?! (?:is )?guaranteed)|overtime (?:is )?not (?:available|allowed|offered)|overtime:\s*no\b)')
        flag('ot',r'\b(?:overtime|ot)\b')
        for m in SCHEDULE.finditer(body):
            a,b = int(m[1]),int(m[2] or m[1])
            if 0 < a <= b <= (7 if m[3][0]=='d' else 21) and narrative.work_schedule(m):
                schedules.add((a,b,m[3][0]))
        for days in narrative.weekly_rotations(body):
            schedules.add((days,days,'d'))
        for m in OT.finditer(body):
            if different_job(m):
                found['otherOT'].add(page)
            rates.add(float(m[1].replace(',','')))
        for pat in (FORWARD, BACK):
            for m in pat.finditer(body):
                if pat is BACK and (m[4] and not m[5] or re.match(r'\s*(?:credit|out|pool|:|\$)',body[m.end():m.end()+12])):
                    continue
                if different_job(m):
                    found['otherRole'].add(page)
                unit = {'h':'hour','d':'day','s':'shift','w':'week'}.get((m[5] or m[6] or ' ')[0], 'other')
                low,high = float(m[2].replace(',','')),float(m[3].replace(',','')) if m[3] else None
                op = 'range' if high is not None else '>=' if m[4] or m[1] in ('at least','over') else '<=' if m[1]=='up to' else '~' if m[1] else '='
                q = dict(page=page,low=low,high=high,unit=unit,op=op)
                if q not in prices:
                    prices.append(q)
    return found, prices, schedules, rates


def analyze(text,fields,data,terms,policy=None):
    """Keep assumptions out of offer fields, baseline and seasonal forecasts."""
    facts,quotes,schedules,rates = scan(text,fields.get('role'))
    lines = {9:[],10:[],13:[]}
    warnings,rows = [],[]
    get = lambda k: data.get(k) if data.get(k) is not None else fields.get(k)
    pages = sorted(facts['tips'] | {q['page'] for q in quotes})
    def warn(code,message,where=None):
        warnings.append(dict(code=code,message=message,pages=sorted(pages if where is None else where)))
        lines[13].append(message)
    schedule = next(iter(schedules)) if len(schedules)==1 else None
    result = dict(quotes=quotes, warnings=warnings, lines=lines, rows=rows, overtime={},
                  shiftRange=list(schedule[:2]) if schedule else [], shiftBasis=('day' if schedule[2]=='d' else 'shift') if schedule else None)
    terms = terms or []
    advertised = get('tips')=='included' or any(t.get('basis')=='included' and t.get('key')=='rate' for t in terms)
    included = advertised or facts['included']
    conflict = len({(q['low'],q['high'],q['unit'],q['op']) for q in quotes})>1
    tipped = bool(get('tips') or quotes or (facts['tips'] and not facts['noTips'] and get('tips') is not False))
    denied = bool(facts['noTips'] or get('tips') is False)
    blocked = bool(conflict or facts['otherRole'] or denied or facts['pool'] or facts['service'])
    mixed=denied and bool(facts['possible'])
    if mixed:
        warn('tip_mixed','表格或部分职责没有小费，但正文另有可能收小费的描述。按岗位拆开班数、留存和分池规则。未确认的班次不加小费，不用来抵扣时薪。',facts['possible']|facts['noTips'])
    elif conflict or facts['otherRole'] or denied and tipped:
        warn('tip_conflict','小费资格、岗位归属或报价存在歧义，先核实本人岗位适用条款，暂停套算小费。',set(pages)|facts['noTips'])
    if facts['pool'] or facts['service']:
        warn('tip_share','出现分池、分成或服务费条款，请核实个人留存额及到账日期，不能把总额都计作个人小费。',facts['pool']|facts['service'])
    if tipped:
        lines[9].append(('文中提示小费会浮动。' if facts['variable'] else '')+'小费按实际留存额单列，情景报价不代表保底。')
    for q in quotes[:6]:
        amount = {'range':'','=':'','~':'约','>=':'参考起点 ','<=':'最高 '}[q['op']] + usd(Decimal(str(q['low'])))
        if q['high'] is not None:
            amount += '–'+usd(Decimal(str(q['high'])))
        lines[9].append(f"第 {q['page']} 页小费 {amount} / {UNITS[q['unit']]}。")
    if included:
        warn('tips_included','报价可能已含小费或浮动收入，请确认独立现金时薪，暂停重复叠加和加班推算。',facts['included'] or pages)
        return result
    if not get('rate'):
        return result
    cash_rate = Decimal(str(get('rate')))
    hours = Decimal(str(get('hours') or 0))
    pct = Decimal(str(get('pct') if get('pct') is not None else 10))
    policy = policy or {}
    minimum = Decimal(str(policy['minimum'])) if policy.get('minimum') else None
    cash_min = Decimal(str(policy.get('cashMinimum') or 0))
    invalid_credit = minimum and (cash_rate < cash_min or cash_rate < minimum and (policy.get('noCredit') or not tipped or denied))
    if invalid_credit:
        warn('cash_floor','现金报价低于所给参考标准且未确认可抵扣，请核实当地规则、适用日期和最低现金工资，不推定抵扣有效。')
        blocked = True
    def rounded(value):
        return value.quantize(Decimal('0.01'),rounding=ROUND_HALF_UP)
    def add(label,tips,top,total):
        rows.append(dict(label=label,hours=float(hours),cash=cents(cash_rate*hours),tips=None if tips is None else cents(tips),
                         topUp=None if top is None else cents(top),gross=cents(total),after=cents(total*(1-pct/100))))
    if tipped and 0 < hours <= 40:
        base = rounded(cash_rate*hours)
        add('只看报价现金',None,None,base)
        if minimum and cash_rate<minimum:
            gap = rounded(minimum*hours)-base
            add('若适用参考下限且零小费',Decimal(0),gap,base+gap)
            note = '不假设可以用小费冲抵这笔差额。' if invalid_credit else '只有在允许抵扣且满足条件时，才按实际可抵扣小费减少差额。'
            lines[10].append(f'若全周适用 {usd(minimum)}/小时且无小费，参考总额 {usd(base+gap)}，现金差额 {usd(gap)}。'+note)
        if policy.get('state')=='MA' and minimum and cash_rate<minimum:
            lines[10].append('马萨诸塞州需在每班结束时核对差额。零小费行假定每班均无小费。各班留存不同，不可用高小费班抵消其他班的缺口。')
            blocked=True
        if quotes and not blocked:
            q = quotes[0]
            u = q['unit']
            counts = [hours] if u=='hour' else [1] if u=='week' else []
            if schedule and (u=='shift' or u=='day' and schedule[2]=='d'):
                counts = sorted(set(schedule[:2]))
                if schedule[2]=='d' and u=='shift':
                    lines[9].append('班数按每工作日一班试算，需核实拆班和实际有小费的班次。')
            if not counts or q['high'] is not None and q['high'] < q['low']:
                warn('tip_unit','核实小费计价单位、报价范围和每周有效班次后再换算。')
            else:
                for n in counts:
                    for v in sorted({q['low'],q['high'] if q['high'] is not None else q['low']}):
                        amount = Decimal(str(v))
                        tips = rounded(amount*n)
                        top = max(Decimal(0),rounded(minimum*hours)-base-tips) if minimum else None
                        add(f'假设 {n} {UNITS[u]} × {usd(amount)}',tips,top,base+tips+(top or 0))
        lines[10].append(f'按单周试算，预扣 {pct}% 仅供模拟，未扣住宿生活费。')
    elif tipped:
        lines[10].append('常规周工时缺失或超过 40 小时，小费与加班需按逐周排班核算。')
    if get('overtimeRate') is not None:
        rates.add(get('overtimeRate'))
    if facts['otherOT']:
        warn('ot_conflict','加班费率可能属于其他岗位，暂不套算。',facts['otherOT'])
        return result
    if len(rates)>1 or get('overtimeAvailable') and facts['noOT']:
        warn('ot_conflict','加班费率或可用性有歧义，暂不套算。',facts['ot'])
        return result
    if facts['noOT'] or get('overtimeAvailable') is False:
        if hours>40:
            warn('ot_hours','工时超过 40 小时，但文中不提供加班。请核对每周实际排班、豁免及超时结算。',facts['ot'])
        elif rates:
            lines[13].append('虽列有费率，但文件表示不提供加班，预算按零加班。')
        return result
    if not rates and not get('overtimeAvailable') and hours<=40:
        return result
    listed = Decimal(str(next(iter(rates)))) if rates else None
    if (tipped and not minimum) or blocked and (tipped and not mixed or minimum and cash_rate<minimum):
        lines[13].append('待核实适用工资下限、个人小费资格与可抵扣额，暂不推算加班现金时薪。')
        return result
    regular = max(cash_rate, minimum or cash_rate)
    credit = regular-cash_rate
    example = regular*Decimal('1.5')-credit
    weekly = 40*cash_rate+5*example
    result['overtime'] = dict(listed=float(listed) if listed is not None else None,regular=float(regular),credit=float(credit),
                              exampleCash=cents(example),difference=cents(example-listed) if listed is not None else None,
                              cash45=cents(weekly))
    lines[13].append('仅假设适用每工作周超过 40 小时的加班规则、无豁免和其他计薪项目，且抵扣合法并有足额实际小费。' if credit else '仅假设适用每工作周超过 40 小时的加班规则、无豁免和其他计薪项目。')
    lines[13].append(f'加班现金时薪示例 {usd(regular)} × 1.5 − {usd(credit)} = {usd(example)}。45 小时现金合计 {usd(weekly)}，未加小费。')
    if hours>40:
        extra=hours-40
        at_hours=40*cash_rate+extra*example
        result['atHours']=dict(hours=float(hours),extra=float(extra),cash=cents(at_hours),
                               premium=cents(at_hours-hours*cash_rate),
                               statedCash=cents(40*cash_rate+extra*listed) if listed is not None else None)
        lines[9].append(f'若同一工作周实际为 {hours:g} 小时，按第 13 项条件，前 40 小时加 {extra:g} 小时加班的现金工资为 {usd(at_hours)}，比全按基础时薪多 {usd(at_hours-hours*cash_rate)}。不另加到基础工资或其他工时情景。')
        if listed is not None and listed!=example:
            lines[9].append(f'若加班部分按表列费率，该周现金工资为 {usd(40*cash_rate+extra*listed)}。须核实两种算法的适用性。')
    if listed is not None:
        lines[13].append(f'表列 {usd(listed)}/小时，试算减表列每小时差 {usd(example-listed)}，5 小时差 {usd((example-listed)*5)}。请核实适用口径，不据此认定违规。')
    return result
