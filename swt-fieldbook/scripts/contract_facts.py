"""Read short, anchored clauses missed by a label-only parser.

Do not pass prose through. Dates must be anchored to the event they describe.
Keep examples, gross rent and conditional rebates separate.
"""
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
import re

import installments
import logistics
from terms import CUR, NUM

_LABEL = (r'(?:host company name|employer(?: name)?|company name|job title|position(?: title)?|'
          r'role|(?:job |work )?location|city, state|(?:work|employment|job) dates|(?:employment|work) period|'
          r'start date|end date|pay rate|hourly wage|average hours/week|weekly rent)')
_COLUMN = re.compile(rf'^({_LABEL})(?:\t+|[ \t]{{2,}})(\S.*)$', re.I)
_STANDALONE = re.compile(_LABEL, re.I)


def form_lines(body):
    """Restore missing delimiters in two-column exports. Never consume another label."""
    rows = [row.strip() for row in body.splitlines() if row.strip()]
    for i, row in enumerate(rows):
        pair = _COLUMN.fullmatch(row)
        if pair and not pair[2].startswith((':', '?')):
            yield pair[1]+': '+pair[2]
        elif _STANDALONE.fullmatch(row) and i+1 < len(rows):
            value = rows[i+1]
            if (not _STANDALONE.fullmatch(value) and not _COLUMN.fullmatch(value)
                    and ':' not in value and len(value) < 100 and not value.endswith('?')
                    and not re.search(r'(?i)^(?:contact|address|duties|responsibilities|description|'
                                      r'phone|passport|student|employee|signature)\b',value)):
                row += ':'
            yield row
        else:
            yield row


def work_dates(label, value, page, put):
    if label not in ('work dates','employment dates','employment period','work period','job dates'):
        return
    pair = logistics._PAIR.fullmatch(re.sub(r'\s*\(\d+ weeks?\)\.?$', '', value, flags=re.I))
    if not pair:
        return
    years = set(re.findall(r'\b20\d\d\b', value))
    year = int(next(iter(years))) if len(years)==1 else None
    try:
        a,b = [logistics._parse_day(token, year) for token in pair.groups()]
    except ValueError:
        return
    if a <= b:
        put('start',a.isoformat(),page)
        put('end',b.isoformat(),page)


_WEEKDAY = r'(?:(?:mon|tues?|wed(?:nes)?|thu(?:rs)?|fri|sat(?:ur)?|sun)(?:day)?[.,]? )?'
_EVENT = r'\s*(?:(?:date|is|will be|due|paid|issued|arrives|on|scheduled for) )*[:=]? *'
_DATE = rf'{_EVENT}{_WEEKDAY}({logistics._DATE})(?!\w)'
_CHECKIN = re.compile(r'\b(?:move[- ]in|check[- ]in)'+_DATE)
_FIRSTPAY = re.compile(r'\bfirst (?:pay ?(?:day|check|cheque)|wage payment)'+_DATE)
_SLOW = re.compile(r'\b(slow|quiet|busy|peak) weeks?\b *(?:may |could |can |will |typically )?'
                   r'(?:have |be |see |include |mean |: *)?(\d{1,3}(?:\.\d+)?)'
                   r'(?= (?:paid |scheduled )?(?:hours?|hrs?)\b|[.!,;]|$)')
_OVERTIME = re.compile(r'\b(?:hours?(?: worked)? |overtime )?(?:above|over|after|beyond|in excess of) '
                       r'(\d{1,3})(?: (?:hours?|hrs?))?\b'
                       r'(?: ?/| (?:in|per|a|each|every) )(?:one |a |the |each )?'
                       r'(?:[a-z]+[-–][a-z]+ )?(?:work ?)?week\b')
_MULTIPLE = re.compile(r'\b(?:(1\.5(?:0)?|2(?:\.0+)?) *(?:times|[x×])(?: (?:the |your )?(?:base|regular|normal)(?: hourly)? (?:pay|rate|wage))?|time and a half)(?!\w)')
_REBATE = r'(?:housing|rent(?:al)?|lodging) (?:rebate|reimbursement|refund)'
_PRICE = CUR+rf'({NUM})'
_REFUND = re.compile(rf'(?:{_PRICE} {_REBATE}\b|\b{_REBATE} *(?:of |is |: *)?{_PRICE})')
_NEG = re.compile(r"\b(?:not|without|cannot|won't|never|no|neither|might not|unavailable)\b")


def _day(token, year):
    try:
        return logistics._parse_day(token, year).isoformat()
    except ValueError:
        return None


def _annotate(result, key, value, page, section, message, unit='unknown'):
    result['terms'].append(dict(key=key,op='=',value=value,unit=unit,basis='conditional',
                                page=page,section=section,message=message))


def observe(parts, candidates, put, warn, result):
    """Resolve cross-page terms once, keeping original page evidence."""
    facts = result['contractFacts'] = {}
    signals = {}
    def note(k,v,p):
        if v is not None:
            signals.setdefault(k,{}).setdefault(v,set()).add(p)

    def one(source,k):
        values = source.get(k,{})
        return next(iter(values)) if len(values)==1 else None

    def pages(source,k):
        return set().union(*source.get(k,{}).values())

    def keep(k):
        value = one(signals,k)
        if value is not None:
            result['evidence'][k] = sorted(pages(signals,k))
            facts[k] = value
        elif signals.get(k):
            warn('conflict_'+k,'多处条款数值不一致，待核实 '+k+'。',pages(signals,k))
        return value

    years = {int(d[:4]) for k in ('start','end') for d in candidates.get(k,{})}
    years.update(candidates.get('year',{}))
    year = next(iter(years)) if len(years)==1 else None
    for p,part in enumerate(parts,1):
        body=' '.join(part.lower().replace('’',"'").split())
        if re.search(r'\b(?:a |this |is |position:? )?non[- ]tipped (?:position|role|job)\b',body):
            put('tips',False,p)
        if re.search(r'\b(?:overtime (?:is |hours are )?not guaranteed|no (?:guaranteed overtime|overtime (?:is )?guaranteed))\b',body):
            note('overtimeGuaranteed',False,p)
        if re.search(r'\b(?:no (?:minimum |weekly )?hours (?:are )?guaranteed|(?:minimum |weekly )?hours (?:are |will be )?not guaranteed)\b', body):
            note('hoursGuaranteed',False,p)
        for match in re.finditer(r'\b(?:pay(?:checks?)?|wages?) (?:is |are |will be )?(?:issued|paid|sent|deposited) (bi[- ]?weekly|every (?:two|2) weeks|weekly)\b',body):
            put('payPeriod',1 if match[1]=='weekly' else 2,p)
        for match in _CHECKIN.finditer(body):
            before=re.split(r'[.!?;]',body[:match.start()])[-1][-90:]
            if (re.search(r'\b(?:housing|deposit|dorm|rent|room|accommodation|lodging)\b',before)
                    or 'move' in match[0] or match[0].startswith(('check-in date','check in date'))):
                if not _NEG.search(before) and not re.search(r'\b(?:before|after|prior to|office|hotel|work|shift)\b',before):
                    put('arrivalDate',_day(match[1],year),p)
        for match in _FIRSTPAY.finditer(body):
            if not _NEG.search(re.split(r'[.!?;]',body[:match.start()])[-1][-48:]):
                note('firstPayDate',_day(match[1],year),p)
        for clause in re.split(r'(?<=[.!?;]) +',body):
            if not _NEG.search(clause):
                for m in _SLOW.finditer(clause):
                    if 0<=float(m[2])<=168 and re.search(r'\b(?:hours?|hrs?)\b',clause):
                        note('hoursLow' if m[1] in ('slow','quiet') else 'hoursHigh',float(m[2]),p)
            threshold=_OVERTIME.search(clause)
            if threshold and not _NEG.search(clause) and re.search(r'\b(?:paid|pay|overtime|rate)\b',clause):
                multiples = list(_MULTIPLE.finditer(clause))
                if len(multiples)==1 and 0<int(threshold[1])<=168 and not re.search(r'\b(?:daily|holiday|bonus|may|up to|example)\b',clause):
                    note('weeklyOvertime',(int(threshold[1]),float(multiples[0][1] or 1.5)),p)
            for m in _REFUND.finditer(clause):
                if (_NEG.search(clause[:m.start()]) or re.search(r'\b(?:deposit|up to|estimated|may|per week|monthly|weekly|each)\b',clause)):
                    continue
                note('housingRebate',float((m[1] or m[2]).replace(',','')),p)
                if re.search(r'\b(?:if|provided|contingent|after completing|upon completion|conditional)\b',clause):
                    note('rebateConditional',True,p)
                if re.search(r'\b(?:last|final) pay ?check\b',clause):
                    note('rebateFinalPay',True,p)
                if re.search(r'\b(?:pay|paid) [^.]{0,30}(?:install?ments?|rent|payments?) on time\b',clause):
                    note('rebateTimelyPayments',True,p)
                if re.search(r'\b(?:work through|complete (?:the |your )?(?:season|contract|term))\b',clause):
                    note('rebateCompletion',True,p)
        _housing(body,p,note)
        # An unrelated checkbox ("Tipped Position: No") is not a training negation.
        training_text = re.sub(r"(?im)^([a-z /-]+[?:]+[ \t]*(?:yes|no))[ \t]*$",r"\1.",part.lower())
        _training(' '.join(training_text.split()),p,note)

    if (band := keep('trainingRange')):
        weeks, low, high = band
        refs = pages(signals,'trainingRange')
        facts.pop('trainingRange')
        if (any(w != weeks for w in candidates.get('trainingWeeks',{}))
                or any(not low<=h<=high for h in candidates.get('trainingHours',{}))):
            warn('training_range','培训时段或工时与表列值未对齐，暂不合并计算。',refs|pages(candidates,'trainingHours')|pages(candidates,'trainingWeeks'))
        else:
            facts.update(trainingWeeks=weeks,trainingHoursLow=low,trainingHoursHigh=high)
            for key in ('trainingWeeks','trainingHoursLow','trainingHoursHigh'):
                result['evidence'][key]=sorted(refs)
            _annotate(result,'trainingRange',low,min(refs),4,
                      f'前 {weeks} 周培训预计每周 {low:g}–{high:g} 小时。与全季周均分开，培训时薪另核，不能当作保底。','h/week')
            result['terms'][-1].update(op='range',high=high)
    _lease_facts(keep, pages, signals, candidates, put, warn, result)
    for k,description in [('hoursLow','淡周'),('hoursHigh','忙周')]:
        h=one(signals,k)
        if h is not None and not candidates.get(k):
            for p in pages(signals,k):
                put(k,h,p)
                _annotate(result,k,h,p,5,f'文件举例{description} {h:g} 小时，属于演算情景，不代表保底或上限。','h/week')
    if keep('hoursGuaranteed') is False:
        _annotate(result,'hoursGuaranteed',False,min(pages(signals,'hoursGuaranteed')),5,'未保证最低工时，淡周可能更少。')
    if keep('overtimeGuaranteed') is False:
        _annotate(result,'overtimeGuaranteed',False,min(pages(signals,'overtimeGuaranteed')),9,'不保证排到加班。是否有加班机会和实际加班如何计薪需分开核对。')
    overtime = one(signals,'weeklyOvertime')
    if overtime:
        threshold,multiple=overtime
        evidence=pages(signals,'weeklyOvertime')
        for k,v in [('overtimeThreshold',threshold),('overtimeMultiplier',multiple)]:
            facts[k] = v
            result['evidence'][k]=sorted(evidence)
        rate=one(candidates,'rate')
        note_rate=''
        if rate and one(candidates,'tips') is False:
            amount=float((Decimal(str(rate))*Decimal(str(multiple))).quantize(Decimal('.01'),rounding=ROUND_HALF_UP))
            for p in evidence|pages(candidates,'rate'):
                put('overtimeRate',amount,p)
            note_rate=f'按单一底薪推算每小时 ${amount:g}，需与工资单核对。'
        _annotate(result,'overtimeMultiplier',multiple,min(evidence),9,
                  f'文件写每工作周超过 {threshold} 小时的部分按 {multiple:g} 倍计薪。'+note_rate)
    elif signals.get('weeklyOvertime'):
        warn('conflict_overtime_terms','加班门槛或倍率存在多个口径，需逐项核对。',pages(signals,'weeklyOvertime'))
    first=keep('firstPayDate')
    if first:
        refs=pages(signals,'firstPayDate')
        _annotate(result,'firstPayDate',first,min(refs),9,'首笔计划发薪日期 '+first+'，与实际到账日可能不同。')
        arrival=one(candidates,'arrivalDate')
        if arrival:
            elapsed=(date.fromisoformat(first)-date.fromisoformat(arrival)).days+1
            refs=refs|pages(candidates,'arrivalDate')
            if 1<=elapsed<=730:
                for p in refs:
                    put('firstPayDay',elapsed,p)
            else:
                warn('first_pay_calendar','首薪与入住日期未对齐，核实年份和开始日期。',refs)
    rebate = keep('housingRebate')
    if rebate is not None:
        condition=keep('rebateConditional')
        final=keep('rebateFinalPay')
        checks=[]
        if keep('rebateCompletion'):
            checks.append('工作至约定日期')
        if keep('rebateTimelyPayments'):
            checks.append('按期缴租')
        message = f'住宿返款 ${rebate:g}，' + ('随末次薪资支付，' if final else '')
        message += ('须'+'、'.join(checks)+'，' if checks else '有条件，' if condition else '条件待核，')
        _annotate(result,'housingRebate',rebate,min(pages(signals,'housingRebate')),6,
                  message+'不预先抵扣房租或入住垫款。','USD')


def _training(body,p,note):
    period = rf'(?:first|initial) ({installments._C}) weeks? (?:of |in |for )?training\b'
    hours = r'(\d{1,3}(?:\.\d+)?) *(?:-|–|—|to|and) *(\d{1,3}(?:\.\d+)?) (?:paid )?(?:hours?|hrs?) *(?:per |a |/|each ) *(?:week|wk)\b'
    for clause in re.split(r'(?<=[.!?;]) +',body):
        if not ('training' in clause and 'week' in clause) or _NEG.search(clause):
            continue
        periods = list(re.finditer(period,clause))
        bands = list(re.finditer(hours,clause))
        if len(periods)!=1 or len(bands)!=1:
            continue
        phase, band = periods[0], bands[0]
        if re.search(r'\b(?:after|before|beyond|following|excluding|once|post) (?:the |your )?$',clause[:phase.start()]):
            continue
        between = clause[min(phase.end(),band.end()):max(phase.start(),band.start())]
        if len(between)>80 or re.search(r'\b(?:later|then|after|thereafter|instead|another|regular|other|subsequent)\b',between):
            continue
        n = installments._count(phase[1])
        low,high = map(float,band.groups())
        if 0<n<=52 and 0<=low<high<=168:
            note('trainingRange',(n,low,high),p)


def _housing(body,p,note):
    if not re.search(r'\b(?:housing|lodging|rent|lease|dorm|accommodation)\b',body):
        return
    # Require an explicit relation to rent. A 12-week term is not a bill count.
    for match in re.finditer(rf'\b({installments._C}) (?:equal )?(?:rent(?:al)? |housing )?(?:payments?|install?ments?)\b',body):
        surrounding=body[max(0,match.start()-120):match.end()+50]
        before=re.split(r'[.!?;]',body[:match.start()])[-1][-70:]
        if (_NEG.search(before) or re.search(r'\b(?:up to|at least|approximately|or more|between|deposit|fees?|uniform|training)\b',before)
                or re.match(r' (?:of |for )?(?:a |the )?(?:deposit|fee|uniform)',body[match.end():])):
            continue
        if re.search(r'\b(?:rent|rental|housing)\b',match[0]) or re.search(r'\b(?:rent|rental|housing)\b',before) or (
                re.search(r'\btotal rent\b',surrounding)
                and re.match(r' (?:below |listed )?(?:cover|make up|represent)',body[match.end():])):
            note('paymentCount',installments._count(match[1]),p)
    for match in re.finditer(rf'\b(?:weekly (?:average )?(?:price|cost|rent)|(?:weekly )?(?:rent|housing|lodging)(?: costs?)?) *'
                             rf'(?:(?:varies |ranges? )?from |is |: *)?(?:typically |usually |estimated )?(?:between )?{_PRICE} *(?:-|–|—|to|and) *(?:{CUR})?({NUM}) *(?:per |a |/) *week\b',body):
        if not re.search(r'\b(?:room|unit|apartment|house)\b',body[match.end():match.end()+20].split('.')[0]):
            low,high = (float(s.replace(',','')) for s in match.groups())
            if 0<=low<high:
                note('rentRange',(low,high),p)
    for match in re.finditer(r'\b(?:(\d{1,2}) weeks?,? (?:as |is )?(?:a |the )?minimum (?:length of stay|stay|rental period|lease term)|'
                             r'minimum (?:length of stay|stay|rent(?:al)? (?:term|period)|lease (?:term|period)) *(?:of |is |: *)?(\d{1,2}) weeks?\b|'
                             r'(?:rent|housing) (?:is )?(?:charged |billed )?for (?:at least |a minimum of )(\d{1,2}) weeks?\b)',body):
        if not _NEG.search(re.split(r'[.!?;]',body[:match.start()])[-1][-45:]):
            n=int(next(x for x in match.groups() if x))
            if 0<n<=52:
                note('minRentWeeks',n,p)
    if 'deposit' not in body:
        return
    dep=r'(?:(?:housing|security|rental) )?deposit'
    for match in re.finditer(rf"\b{dep} *(?:of |is |: *)?(?:equal to |equivalent to )?({installments._C})"
                             rf"(?: *(?:-|–|—|or|to) *({installments._C}))? weeks?'? (?:of )?rent\b",body):
        lead = re.split(r'[.!?;]',body[:match.start()])[-1][-70:]
        if _NEG.search(lead) or re.search(r'\b(?:equipment|uniform|key|up to|at least|additional)\b',lead):
            continue
        low,high=installments._count(match[1]),installments._count(match[2] or match[1])
        if 0<low<=high<=52:
            due = bool(re.match(r' *(?:due |payable )?(?:upon|on|at) (?:your )?(?:arrival|check[- ]in|move[- ]in)\b',body[match.end():]))
            note('depositWeeks',(low,high,due),p)
            if re.search(r'\bmost (?:housing|landlords|providers|rooms|apartments|units)\b',lead):
                note('mostHousing',True,p)
    for match in re.finditer(rf'\b(?:required to pay|must pay|shall pay) (?:a |the )?{_PRICE} {dep} (?:prior to|before) (?:your )?arrival\b|'
                 rf'\b{dep} (?:of )?{_PRICE} (?:is )?due (?:prior to|before) (?:your )?arrival\b',body):
        if not _NEG.search(re.split(r'[.!?;]',body[:match.start()])[-1][-28:]):
            note('depositPrior',True,p)
    for match in re.finditer(rf'{_PRICE} (?:of|from) (?:the |your |this )?{dep} (?:is|will be) (?:refundable|refunded|returned)\b',body):
        note('depositRefund',float(match[1].replace(',','')),p)
    for match in re.finditer(rf'{dep}[^.!?;]{{0,65}}(?:\. )?of this amount,? {_PRICE} '
                             rf'(?:is |will be )?non[- ]?refundable (?:as |for )(?:an? )?(?:administrative|admin) fee\b',body):
        note('depositAdminFee',float(match[1].replace(',','')),p)
    for match in re.finditer(rf'\bif (?:your |the )?(?:room|unit|apartment|house|housing) '
                             rf'(?:includes|has|is equipped with) (?:a )?(?:washer(?: and dryer)?|laundry[^.!?;]{{0,14}}),? '
                             rf'(?:an additional |another )?{_PRICE} (?:will be |is )?(?:withheld|deducted|taken) from (?:the |your )?{dep}\b',body):
        note('depositConditionalFee',float(match[1].replace(',','')),p)
    for match in re.finditer(r'\bwithin (?:[a-z-]+ )?\(?(\d{1,3})\)? days after (?:the )?(?:termination|end) of (?:this |your |the )?lease\b',body):
        tail=body[match.end():match.end()+540]
        if re.search(r'\b(?:return|refund)\b.{0,30}\bdeposit\b',tail):
            note('depositDeadlineDays',int(match[1]),p)
            if re.search(r'written statement',tail):
                note('depositStatement',True,p)
            if re.search(r'only (?:be )?processed to a valid u\.?s\.? bank account',tail):
                note('usBankRequired',True,p)
            if re.search(r'after all [^.]{0,40}vacated',tail):
                note('allVacated',True,p)
            if re.search(r'written notice.{0,50}ach',tail):
                note('writtenACH',True,p)


def _lease_facts(keep,pages,signals,candidates,put,warn,result):
    keep('paymentCount')
    if (bounds:=keep('rentRange')):
        low,high=bounds
        result['contractFacts'].update(rentLow=low,rentHigh=high)
        result['contractFacts'].pop('rentRange')
        refs=pages(signals,'rentRange')
        for key in ('rentLow','rentHigh'):
            result['evidence'][key]=sorted(refs)
        _annotate(result,'rentRange',low,min(refs),6,
                  f'正文周租 ${low:g}–${high:g}，按房源确认本人适用价。表列周费另作情景，两者不叠加。','USD/week')
        result['terms'][-1].update(op='range',high=high)
        if any(not low<=v<=high for v in candidates.get('rent',{})):
            warn('rent_bounds','表列金额超出正文租金范围，请确认房源与计价单位。',refs|pages(candidates,'rent'))
    if (plan:=keep('depositWeeks')):
        low,high,due=plan
        facts=result['contractFacts']
        facts.pop('depositWeeks')
        refs=pages(signals,'depositWeeks')
        facts.update(depositWeeksLow=low,depositWeeksHigh=high)
        for key in ('depositWeeksLow','depositWeeksHigh'):
            result['evidence'][key]=sorted(refs)
        when=''
        if due and 'depositPrior' not in signals:
            facts['depositOnArrival']=True
            result['evidence']['depositOnArrival']=sorted(refs)
            when='，抵达时缴纳'
        quantity=str(low) if low==high else f'{low}–{high}'
        scope='多数房源' if keep('mostHousing') else '所述房源'
        message=f'{scope}押金按 {quantity} 周租金计{when}。'
        # Compute only from the matching personal rent band, never a template
        # estimate alone, a different option, or another deposit amount.
        if bounds and not candidates.get('deposit') and refs & pages(signals,'rentRange'):
            def price(n,x):
                return float((Decimal(str(x))*n).quantize(Decimal('.01'),rounding=ROUND_HALF_UP))
            a,b=price(low,bounds[0]),price(high,bounds[1])
            facts.update(depositLow=a,depositHigh=b)
            for key in ('depositLow','depositHigh'):
                result['evidence'][key]=sorted(refs|pages(signals,'rentRange'))
            message+=f'按周租区间推算 ${a:g}–${b:g}，只计一次。'
        _annotate(result,'depositWeeks',low,min(refs),6,message+'另核本人房源、付款日和退款条件。','weeks')
        result['terms'][-1].update(op='range',high=high)
    n=keep('minRentWeeks')
    if n is not None:
        refs=pages(signals,'minRentWeeks')
        for p in refs:
            put('minRentWeeks',n,p)
        _annotate(result,'minRentWeeks',n,min(refs),6,
                  f'住宿至少 {n} 周。短住要核对最低计费，超过该期限另按实际租期核实。')
    if keep('depositPrior'):
        _annotate(result,'depositPrior',True,min(pages(signals,'depositPrior')),6,
                  '押金要求抵达前预付。先通过项目方核对收款方、预付截止日和取消退款规则。')
    for key,title in [('depositAdminFee','管理费不退'),('depositConditionalFee','有指定洗衣设备时另扣')]:
        if (value:=keep(key)) is not None:
            _annotate(result,key,value,min(pages(signals,key)),6,
                      f'押金内扣，{title} ${value:g}，勿另作一笔付款。','USD')
    keep('depositRefund')
    if (days:=keep('depositDeadlineDays')):
        message=f'租约终止后 {days} 天内'
        checks=[]
        if keep('allVacated'):
            checks.append('全员搬离')
        if keep('writtenACH'):
            checks.append('书面通知 ACH 退款指示')
        if checks:
            message+='，并须'+'、'.join(checks)
        message+='，退押金'+('或给出书面扣款说明' if keep('depositStatement') else '')+'。'
        if keep('usBankRequired'):
            message+='退款仅至有效美国银行账户。不要在聊天中提供账号。'
        _annotate(result,'depositDeadlineDays',days,min(pages(signals,'depositDeadlineDays')),6,
                  message+'这是处理时限，不能当作到账保证。','days')
