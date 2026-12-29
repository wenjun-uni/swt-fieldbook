"""Reconcile finite rent schedules within ONE housing option, never infer dates."""
import re
from decimal import Decimal

_WORDS = 'one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen'.split()
_C = r'(?:\d{1,2}|'+'|'.join(_WORDS)+')'
_M = r'(?:usd *\$?|\$) *(?P<price>\d{1,3}(?:,\d{3})+|\d{1,6})(?:\.(?P<cents>\d{1,2}))?(?![\d,]\d|\d)'
_P = r'(?:weeks?|wk|months?|pay ?checks?|pay periods?|weekly|monthly)'
_UNIT = rf'(?:/ *|(?:a|each|per|every) +)?(?P<period>{_P})\b'
_HOUSE = r'\b(?:rent(?:al)?|housing|lodging|accommodations?|lease|room and board)\b'
_COMPANY = r'\b(?:employer|host(?: company)?|company|resort|hotel|business|we)\b'
_COVER = r'\b(?:cover\w*|pay(?:s|ing)?|paid|prepay\w*|advance\w*|subsid\w*|contribut\w*|reimburs\w*|refund\w*|credit\w*|waiv\w*)\b'
_SCHEDULE = [
    re.compile(rf'\b(?P<count>{_C}) (?:equal )?(?:(?P<period>{_P}) )?(?:rent(?:al)? |housing )?(?:install?ments?|payments?|deductions?) *(?:of|at|x|:|@|×)? *{_M}'),
    re.compile(rf'{_M} *(?:per (?:person|participant|student) *)?{_UNIT} *(?:only )?(?:for|over|x|×) (?:the )?(?:first |initial |a total of )?(?P<count>{_C}) (?:consecutive )?(?P<span>{_P})\b'),
    re.compile(rf'\b(?P<period>weekly|monthly) (?:rent|housing|deduction|payment) *(?:is |will be |of |: *)?{_M} for (?:the )?(?:first )?(?P<count>{_C}) (?P<span>{_P})\b'),
    re.compile(rf'{_M} *(?:x|×) *(?P<count>{_C}) (?P<period>{_P})\b'),
    re.compile(rf'\b(?:first |over |in )(?P<count>{_C}) (?P<period>{_P})\b *(?:of (?:your )?employment *)?[:,@-]? *(?:at |of |is |will be )?{_M}(?= *(?:/|a |per |each |weekly|monthly))'),
]
_FIRST = rf'(?:first|initial) (?:({_C}) )?(?:weeks?|months?|paychecks?|(?:rent |housing )?(?:install?ment|payment)s?)\b|\b(?:week|month|payment|install?ment) (?:one|1)\b'
_END = r'paid (?:off|in full)|no (?:further|more|rent after|rent due after)|then free|free thereafter|install?ments?|payments?|deductions?'
_NO_DEBT = r'\b(?:no repayment|not (?:be )?(?:deduct\w*|repaid|repay\w*)|no need to repay)\b'
_NET = (r'\b(?:after (?:the |an? |employer |company |weekly |housing |rent |\$[\d.]+ )*(?:subsid\w*|credit|discount|contribution)|'
        r'net (?:rent|cost|of)|already (?:included|discounted|subsidized|applied|deducted|reflected)|'
        r'(?:includes?|including|reflects?|less) .{0,42}(?:subsid\w*|credit|discount|contribution)|'
        r'(?:subsid\w*|credit|discount|contribution).{0,40}(?:included|reflected|factored in)|subsidized (?:rent|rate|housing))\b')


def _count(s):
    return int(s) if s.isdigit() else _WORDS.index(s)+1


def _price(m):
    return Decimal(m['price'].replace(',', '') + '.' + (m['cents'] or '00'))


def _unit(name):
    if not name:
        return 'unknown'
    return 'paycheck' if name.startswith('pay') else 'month' if name.startswith('month') else 'week'


def _only(items):
    return next(iter(items)) if len(items) == 1 else None


def _money(value):
    return float(value) if value is not None else None


def _fmt(value):
    return '$' + format(value, 'f').removesuffix('.00')


def _sentences(rows):
    """Keep page anchors. Handle line wraps within a page, not across options."""
    pending = ''
    prev = None
    for page, row in rows:
        if pending and (prev != page or len(pending) > 360 or
                        re.search(r'[.!?;]$',pending) or re.search(r'\b(?:rent|housing|estimated weekly cost|deposit):',row)
                        or re.match(r'(?:the )?(?:employer|company|host company|security deposit|initial|weekly rent|rent is|housing is)\b',row)):
            yield prev, pending
            pending = ''
        prev = page
        for part in re.split(r'(?<=[.!?;]) +',row):
            if pending and re.search(r'[.!?;]$', pending):
                yield prev, pending
                pending = ''
            pending = (pending + ' ' + part).strip()
    if pending:
        yield prev, pending


def _grant_clause(line):
    """Locate a housing payment by the employer, excluding deposit transactions."""
    lead = re.search(_COMPANY,line)
    if not lead:
        return
    after = line[lead.end():]
    benefit = re.match(r"^(?:'s)? *(?:will )?(?:(?:provide|offer)s? )?.{0,35}\b(?:subsidy|stipend|credit)\b", after)
    if not benefit and not re.match(r"^(?:'s)? *(?:(?:will|may|might|can|shall|also|agrees to|does not|will not|directly|has|only|provides?) +){0,4}" + _COVER,after):
        if not re.search(_COVER + r' (?:for )?by (?:the )?$|(?:rent|housing) subsidy (?:from |by )?(?:the )?$', line[:lead.start()]):
            return
        after = line
    if re.search(r'\b(?:deposit|bonus|training|travel|uniform|transportation|meals?)\b', after):
        return
    if not (re.search(_HOUSE, after) or re.search(_FIRST,after) or re.search(r'subsid|reimburs|contribut',after)):
        return
    if re.search(r'\b(?:not|never|no)\b', after) and not re.search(_NO_DEBT,after):
        return
    return after


def _grant(line, amount, count, unit):
    """Return payment type, nominal amount, number of first payments, periodic credit."""
    after = _grant_clause(line)
    if not after:
        return
    if re.search(r'\b(?:repay\w*|repaid|pay (?:it |us )?back|deduct\w*|withheld|advance\w*|loan)\b',line) and not re.search(_NO_DEBT,line):
        kind = 'advance'
    elif re.search(r'\b(?:if|after completion|completion|complete\w*|finish\w*|provided|contingent|conditional|upon successful|end of (?:the |your )?(?:contract|season|program))\b',line):
        kind = 'conditional'
    elif re.search(r'\b(?:may|might|can|up to|eligible|possible|potential|approximately|partial\w*|half)\b|%',line):
        kind = 'unknown'
    elif re.search(r'reimburs|refund|pay you back',line):
        kind = 'reimburse'
    else:
        kind = 'direct'
    first = re.search(_FIRST,after)
    n = _count(first[1]) if first and first[1] else int(bool(first))
    quoted = re.search(_M,after.split(', so')[0])
    cash = _price(quoted) if quoted else amount*n if n and kind!='unknown' else None
    first_unit = re.search(_P,first[0]) if first else None
    if first_unit and _unit(first_unit[0]) != unit:
        return 'unknown',None,0,None
    credit = None
    if quoted:
        periodic = re.match(' *'+_UNIT, after[quoted.end():]) or re.search(r'\b(?P<period>weekly|monthly)\b',after[:quoted.start()])
        if periodic:
            if _unit(periodic['period']) == unit:
                credit = cash
                cash *= n or count
            else:
                kind, cash = 'unknown', None
    if kind=='direct' and (cash is None or cash > amount*count or (n and not credit and cash != n*amount)
                           or (credit and (credit>amount or n>count))):
        kind = 'unknown'
    covered = n if kind == 'direct' and cash == n*amount else 0
    # The cash-flow simulator applies a periodic credit to every bill. A limited
    # grant, deferred refund or first payment cannot also reduce later bills.
    return kind, cash, covered, credit if kind=='direct' and not n else None


def grant_only(line):
    """Separate employer transfers from rent and dated rent installments."""
    return (not re.search(r'\b(?:total|deposit|install?ments?|payments?|first \d+ weeks)\b',line)
            and _grant_clause(line) is not None)


def scan(rows, totals, restricted=False):
    """Only explicit finite payments qualify. A duration or average alone isn't a bill."""
    totals = set(totals)
    evidence, candidates, initial, due, averages, personal = [], {}, set(), set(), set(), set()
    active = False
    sentences = list(_sentences(rows))
    for idx,(page,raw) in enumerate(sentences):
        line = raw.replace('’',"'")
        housing = bool(re.search(_HOUSE,line))
        if housing:
            active = True
        if not active or re.search(r'\b(?:hourly|wages?|tips?|overtime|equipment|airfare|uniform|tax|parking|bus fare|training|bonus)\b',line):
            continue
        if not housing and not re.search(r'payment|install?ment|deduction|repay|pay back|deduct|employer|company|averag|equivalent|equal to|deposit|paid in full|responsible for|only pay|complete|contingent|provided that|subsid',line):
            continue
        evidence.append((page,line))
        if re.search(r'\bdeposit\b',line):
            if re.search(r'(?:before|prior to) (?:your )?(?:arrival|move[ -]?in|check[ -]?in)',line):
                due.add('prior')
            if re.search(r'(?:at|upon|on|due) (?:your |time of )?(?:arrival|move[ -]?in|check[ -]?in)',line):
                due.add('arrival')
        init = re.search(rf'\b(?:initial|first) (?:(?:week.s |weeks |housing |rent |payment |install?ment |of |is |due )*){_M}',line)
        if init and not re.match(r' *(?:security |housing |application |admin\w* )?(?:deposit|fee|charge)',line[init.end():]) and not re.search(_COMPANY,line):
            initial.add(_price(init))
        if re.search(r'averag|equivalent|equal to|effective|works out|spread over|prorated',line):
            avg = re.search(_M+r' *(?:per |a |/ *)?(?:week|wk)\b',line)
            weeks = re.search(rf'\b({_C})[ -]weeks?\b',line)
            if avg and weeks:
                averages.add((_price(avg),_count(weeks[1])))
            continue
        payer = re.search(rf'(?:responsible for|only pay|you (?:will )?pay|participants? (?:will )?pay) (?:only )?({_C}) (?:{_P}|install?ments?|payments?)\b',line)
        if payer:
            personal.add(_count(payer[1]))
        if re.search(r'\b(?:minimum|at least|maximum|up to|estimated|approximately|about|between|stay of|or more|or less)\b|\d *[-–] *\d+ (?:weeks|months|payments)',line):
            continue
        if re.search(_COMPANY+r' (?:will |may )?'+_COVER,line) or (payer and re.search(r'responsible for|only',line)):
            continue
        for pattern in _SCHEDULE:
            m = pattern.search(line)
            if not m:
                continue
            if re.search(r'(?:deposit|fee|refund)\b',line[:m.start()].split(',')[-1]) or re.match(r' *(?:security |housing )?deposit',line[m.end():]):
                continue
            unit = _unit(m['period'])
            if 'span' in m.groupdict() and unit != _unit(m['span']):
                continue
            before = line[:m.start()]
            stated = re.search(_M+r' *(?:, *)?(?:per (?:person|student|participant) *)?(?:(?:to be |will be )?(?:paid|payable|collected|deducted|split|divided) )?(?:in|into|over|:)\s*$',before)
            if stated and housing and not re.search('deposit|fee',before):
                totals.add(_price(stated))
            count, amount = _count(m['count']), _price(m)
            nearby = ' '.join(s for _,s in sentences[idx:idx+2])
            if amount and count and (totals or re.search(r'\b(?:first|only|payments?|deductions?|install?ments?)\b|[×x]',m[0]) or re.search(_END+'|season|total rent',nearby)):
                candidates.setdefault((unit, amount, count),set()).add(page)
            break
    plans = []
    for (unit, amount, count), pages in candidates.items():
        grants = set()
        for i,(p,line) in enumerate(evidence):
            if not re.search(_COMPANY,line):
                continue
            if i+1 < len(evidence):
                next_page, more = evidence[i+1]
                if re.match(r'(?:you (?:must|will)|(?:this|the) (?:amount|payment)|it will) .*(?:repay|deduct|repaid|pay back|complete)|(?:only if|contingent|provided that)\b',more):
                    line += ' ' + more
                    pages.add(next_page)
            grant = _grant(line, amount, count, unit)
            if grant:
                pages.add(p)
                grants.add(grant)
        kind, cash, first, credit = _only(grants) or ('unknown' if grants else 'none',None,0,None)
        already_net = bool(grants and any(re.search(_NET,line) for p,line in evidence))
        if already_net or restricted:
            kind, first, credit = 'unknown', 0, None
        gross, stated = amount*count, _only(totals)
        subsidy = cash if kind == 'direct' else None
        net = gross - (subsidy or 0) if kind != 'unknown' else None
        n = None if kind=='unknown' else count-first if first else count if not subsidy or credit else None
        stated_n = _only(personal)
        inconsistent = len(personal)>1 or (stated_n is not None and n is not None and stated_n != n)
        if stated_n is not None:
            n = stated_n
            if not credit and kind != 'unknown':
                net = n * amount
        avg, weeks = _only(averages) or (None,None)
        delta = abs(net-stated) if stated is not None and net is not None else None
        conflict = (len(candidates)>1 or len(totals)>1 or kind=='unknown' or inconsistent or len(averages)>1
                    or bool(avg and avg*weeks not in {net,stated,gross}) or bool(delta and gross!=stated)
                    or any(v != amount for v in initial))
        timing = len(due) > 1
        if not totals and not re.search(_END, ' '.join(line for p,line in evidence)):
            conflict = True
        messages = [f'按期收租 {_fmt(amount)} × {count} 期 = {_fmt(gross)}。']
        if restricted:
            messages.append('费用可能按整间、区间或含押金报价，不能将分期合计直接作为个人租金。')
        elif kind=='direct':
            messages.append(('雇主直接承担前 '+str(first)+' 期，' if first else '雇主承担') +
                            (f'每期 {_fmt(credit)}，合计 ' if credit else '') + _fmt(cash)+'。')
        elif kind!='none':
            meaning = dict(advance='雇主垫付，须核对偿还或工资扣回',conditional='补贴附带完工等条件',
                           reimburse='事后报销，先按本人垫付',unknown='补贴金额、条件或周期待核')[kind]
            messages.append(meaning + ('，涉及 '+_fmt(cash) if cash else '')+'，不预扣补贴。')
        if already_net:
            messages.append('报价可能已扣减补贴，核对补贴前后金额，避免重复减免。')
        if inconsistent:
            messages.append('本人付款期数与分期或雇主承担期数无法对齐。')
        if net is not None and (subsidy or stated_n):
            messages.append('本人应付推算 '+(f'{n} 期 × {_fmt(amount)} = ' if n and n*amount==net else '')+_fmt(net)+'。')
        if stated is not None:
            messages.append('合同标价 '+_fmt(stated)+'。')
        if avg:
            messages.append(f'均摊 {_fmt(avg)} × {weeks} 周 = {_fmt(avg*weeks)}，不是每期扣款额。')
        if delta and stated!=gross:
            messages.append('个人分期与标价相差 '+_fmt(delta)+'。'+('若标价是补贴前总租，分期合计与标价相差 '+_fmt(abs(gross-stated))+'。' if subsidy else ''))
        if initial=={amount}:
            messages.append(f'首款 {_fmt(amount)} 按已含在分期内核算，不另加一次，签前确认是否抵首期。')
        if timing:
            messages.append('押金同时出现抵达前和入住时支付两种说法，确认首款与押金各自的截止日。')
        if conflict:
            messages.append('分期口径尚未核清，暂停推算总租和净结余。')
        elif net is not None:
            messages.append('按此方案，整季个人租金只计一次 '+_fmt(net)+'，日期需另核。')
        for page,line in evidence:
            if re.search(_M,line) and re.search(r'average|equal to|equivalent|deposit|responsible for|season|total rent',line):
                pages.add(page)
        prefix = '第'+'、'.join(map(str,sorted(pages)))+'页，'
        plans.append(dict(pages=sorted(pages),period=unit,amount=float(amount),count=count,gross=float(gross),
                          subsidy=_money(subsidy),kind=kind,personalCount=n,personal=_money(net),
                          stated=_money(stated),average=_money(avg),averageWeeks=weeks,difference=_money(delta),
                          firstCovered=first,subsidyPerPeriod=_money(credit),nominal=_money(cash),
                          initial=_money(_only(initial)),initialIncluded=initial=={amount},timingConflict=timing,
                          conflict=conflict,lines=[prefix+''.join(messages)]))
    return plans
