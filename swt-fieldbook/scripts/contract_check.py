"""Read-only cross-page checks. Return amounts and page anchors, never source text.

A face amount, a deduction schedule and a damage-clause reference are separate
claims. Even an internally consistent schedule is not a payroll authorization.
"""
from bisect import bisect_right
from decimal import Decimal
import re
import unicodedata

from terms import waived

_M = r'(?:usd *\$?|\$) *(?:\d{1,3}(?:,\d{3})+|\d{1,6})(?:\.\d\d?)?(?!\d|[,.]\d)'
_WORDS = 'one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen'.split()
_N = r'(?:[1-9]\d?|' + '|'.join(_WORDS) + ')'
_CHECK = r'(?:pay[- ]?(?:check|cheque|day|period|slip)s?|checks?)'
_COUNT = re.compile(rf'\b({_N}) (?:equal |consecutive |bi-?weekly |weekly |payroll |security |deposit ){{0,3}}'
                    rf'({_CHECK}|weeks?|install?ments?|deductions?|payments?)\b')
_DEPOSIT = re.compile(r'\b(?:(?:total|security|housing|rental|damage|refundable|room|dorm|apartment|cleaning) ){0,4}deposit\b')
_OTHER = r'(?:uniforms?|shoes?|bikes?|bicycles?|equipment|keys?|card|badge|direct|vehicle|cash|bank|tools?|gear|locker|pet)'
_PAY = rf'\b(?:{_CHECK}|payroll|pay|wages?)\b'
_DEBIT = r'\b(?:deduct\w*|withheld|withhold\w*|taken|taken out|collected|withdra\w*|debited|subtracted|removed)\b'
_DUE = r'\b(?:at|upon|on|when|before|prior to|due by|in advance of) (?:your |the )?(?:arrival|move[ -]?in|check[ -]?in|you arrive|signing)\b|\b(?:up[ -]?front|in advance|prepaid)\b'
_SPLIT = r'\b(?:partial\w*|part of|portion|balance|remaining|remainder|half|rest of|or instead)\b'
_OPTION = r'\b(?:(?:accomm?odation|housing|lodging|room|rental) +)?(?:option|choice|alternative)\b *(?:[:#]|\d+\b|[a-z]\b)'


def _cash(token):
    return Decimal(re.sub(r'[^.\d]', '', token))


def _usd(value):
    return '$' + format(value, '.2f').removesuffix('.00')


def _one(values):
    return next(iter(values)) if len(values) == 1 else None


def _anchor(pages):
    return '第 ' + '、'.join(map(str, sorted(pages))) + ' 页'


def _document(pages):
    text, starts, length = [], [], 0
    for page in pages:
        # Preserve page numbers even if a scan is empty. Avoid joining prices
        # through repeated headers or page counters that resemble bill counts.
        rows = unicodedata.normalize('NFKC', page).lower().replace('’', "'").splitlines()
        clean = ' '.join(' '.join(row.split()) for row in rows if not re.fullmatch(
            r'\s*(?:(?:page )?\d+ *(?:/|of) *\d+|position details)\s*', row))
        clean = ' '.join(clean.split())
        starts.append(length)
        length += len(clean) + 1
        text.append(clean)

    def locate(a, b):
        return list(range(bisect_right(starts, a), bisect_right(starts, b - 1) + 1))

    return ' '.join(text), locate


def _continuation(tail):
    # Do not borrow paycheck terms from the next independent charge or refund.
    parts = re.split(r'(?<=[.!?;]) +', tail)
    clause = parts[0]
    for part in parts[1:3]:
        if not re.match(rf'(?:it |this |you |the amount |we |payable |deduct|taken |from |in |paid |'
                        rf'{_M}|{_N} |the first |first |a deduction |each )', part):
            break
        if re.search(r'\b(?:cleaning|non[- ]?refundable|of (?:the|this) fee|returned|refund)\b', part):
            break
        clause += ' ' + part
    return re.split(r'\b(?:rent|uniform|equipment|laundry|meal|refunded|returned|reimbursed|'
                    r'(?:weekly|monthly) housing|additional cost description|company provides transportation)\b', clause)[0]


def _number(word):
    return int(word) if word.isdigit() else _WORDS.index(word) + 1


def _schedule(clause):
    counts = [m for m in _COUNT.finditer(clause)
              if not re.search(r'(?:usd|\$|\d[.,]) *$', clause[:m.start()])]
    values = list(re.finditer(_M, clause))
    if not counts and len(values) == 1:
        # 'three $55 payroll deductions' or '$55 × 3'. Never parse a
        # duration or occupancy multiplier as a payroll schedule.
        explicit = re.search(rf'\b({_N}) +(\bpayroll +)?{_M} +(payroll +)?(?:deductions?|payments?|install?ments?)\b',clause)
        reverse = re.search(rf'{_M} *[x×] *({_N})\b(?= *[.),;]|$)', clause)
        if explicit or reverse:
            n = (explicit or reverse)[1]
            unit = 'paycheck' if explicit and (explicit[2] or explicit[3]) else 'installment'
            return _cash(values[0][0]), _number(n), unit
    if not counts:
        return None
    if len(values) > 1 or re.search(r'\b(?:up to|about|approximately|minimum|maximum|between)\b|%', clause):
        return None
    nums = {_number(m[1]) for m in counts}
    if len(nums) != 1:
        return None
    count = nums.pop()
    units = {'paycheck' if re.fullmatch(_CHECK, m[2]) else 'week' if m[2].startswith('week')
             else 'installment' for m in counts}
    if {'week', 'paycheck'} <= units:
        return None
    if 'paycheck' in units or ('installment' in units and re.search(r'\b(?:each|per|every) '+_CHECK+r'|\bpayroll deductions?\b', clause)):
        unit = 'paycheck'
    elif 'week' in units:
        unit = 'week'
    else:
        unit = 'installment'
    # A duration by itself (e.g. refundable after four weeks) is not a bill.
    if unit == 'week' and not re.search(r'\b(?:weekly|(?:per|each|every|a) week)\b|/ *week', clause):
        return None
    if values and re.search(r'\b(?:total|split|divided|spread|over)\b', clause) and not re.search(
            r'\b(?:each|per|every|payments? of|deductions? of|install?ments? of)\b', clause):
        return None
    if unit == 'paycheck' and not re.search(_DEBIT + r'|\b(?:per|each|every|from|deductions?|payments?|install?ments?)\b', clause):
        return None
    return (_cash(values[0][0]) if values else None), count, unit


def _deposits(text, locate, evidence):
    totals, references, plans, pages = set(), set(), set(), set()
    debit = first = upfront = unclear = False
    for m in _DEPOSIT.finditer(text):
        left = text[max(0, m.start()-100):m.start()]
        tail = text[m.end():m.end()+270]
        tail = re.split(_DEPOSIT, tail, maxsplit=1)[0]
        if re.match(r' (?:refund|reimbursement)\b', tail):
            continue
        if re.search(_OTHER+r' *$', left) or re.match(rf' (?:for|on) (?:the |your |an? )?{_OTHER}\b', tail):
            continue
        before = re.search(_M + r' *$', left)
        after = re.match(rf' *(?:(?:is|amount|in the amount of|will be|due|of|required|total|costs?|per person) +)*[:=-]? *({_M})', tail)
        amount = None
        start = m.start()
        rest = tail
        if after and not before and not re.match(r' *(?:/|per |every |each |payments?|install?ments?|deductions?|[-–] *\$)', tail[after.end():]):
            amount = _cash(after[1])
            rest = tail[after.end():]
        elif before:
            amount = _cash(before[0])
            start -= len(before[0])
            if re.search(rf'(?:{_OTHER}|(?:return|refund|repay) (?:the |your )?|up to|between|about|part of|portion of|remaining|from a minimum of) *[:=]? *$', left[:before.start()]):
                continue
        clause = _continuation(rest)
        if re.search(rf'\bfor (?:the |your |an? )?{_OTHER}\b', clause):
            continue
        due = bool(re.search(_DUE, clause))
        uncertain = bool(re.search(r'\b(?:not|never|may|might|optionally|optional|can|could|either|or|no)\b', clause))
        payroll = bool(re.search(_DEBIT + '.{0,78}?' + _PAY + r'|\bpayroll ' + _DEBIT, clause))
        payroll = payroll or bool(re.search(rf'{_M}.{{0,28}}\b(?:from|per|each|every) (?:each of |your |the |our |first |{_N} ){{0,5}}{_CHECK}\b', clause))
        if re.search(r'\b(?:refund|return|repay) (?:the |a |your )?$',left):
            continue
        if waived(text[start:m.end()+len(tail)-len(rest)] + clause):
            amount, payroll, clause = Decimal(0), False, ''
        reference = bool(before and re.search(r'\b(?:from|against|out of|off) (?:the |your |our |a )?$', left[:before.start()]))
        plan = None if uncertain or reference else _schedule(clause)
        starts = bool(re.search(r'\b(?:first|initial|starting with)\b', clause))
        if not plan and payroll and starts and amount and not uncertain and not re.search(_M+'|'+_SPLIT, clause):
            if re.search(rf'\bfirst {_CHECK}\b', clause) and not _COUNT.search(clause):
                plan = amount, 1, 'paycheck'
        if amount is None and not (payroll or plan or due):
            continue
        src = locate(start, m.end()+len(tail)-len(rest)+len(clause.rstrip()))
        pages.update(src)
        if amount is not None:
            (references if reference else totals).add(amount)
            evidence.append(dict(kind='damageReference' if reference else 'deposit', value=float(amount), pages=src))
        if reference:
            continue
        if plan:
            plans.add(plan)
            evidence.append(dict(kind='deduction', value=float(plan[0]) if plan[0] is not None else None, count=plan[1], period=plan[2], pages=src))
        if payroll and not uncertain:
            debit = True
        first |= starts and plan is not None
        upfront |= due
        unclear |= bool(re.search(_SPLIT, clause) or (uncertain and (payroll or due)))
    total = _one(totals)
    each, count, unit = _one(plans) or (None, None, None)
    subtotal = each * count if each is not None else None
    options = len(re.findall(_OPTION, text))
    matching = [e for e in evidence if e['kind']=='deduction']
    multi = options > 1 and not (len(matching) >= options and len(plans) == len(totals) == 1)
    if multi:
        total = each = count = unit = subtotal = None
    gap = total - subtotal if total is not None and subtotal is not None and not (unclear or upfront) else None
    conflict = bool(not multi and (gap or len(totals | references) > 1 or len(plans) > 1 or (upfront and debit and not unclear)))
    exclude = debit and not (multi or upfront or unclear or len(totals) > 1 or len(plans) > 1)
    result = dict(total=float(total) if total is not None else None, each=float(each) if each is not None else None,
                  count=count, period=unit, startAtFirst=first and count is not None, payroll=debit and not multi,
                  installmentsTotal=float(subtotal) if subtotal is not None else None,
                  gap=float(gap) if gap is not None else None, conflict=conflict,
                  excludeBeforeFirst=exclude, pages=sorted(pages))
    parts = []
    if multi:
        if plans or debit:
            parts.append('可能有多套房源，须按房源分别核对押金和代扣，不跨房源合并')
    elif conflict or debit or plans:
        if totals:
            parts.append('押金列 ' + ' / '.join(map(_usd, sorted(totals))))
        if count:
            label = {'paycheck':' 张工资单', 'week':' 周', 'installment':' 期'}[unit]
            parts.append(('前 ' if first else '共 ') + str(count) + label + '，' +
                         (_usd(each) + ' × ' + str(count) + ' = ' + _usd(subtotal) if each is not None
                          else '每次金额待确认'))
        if gap:
            parts.append('分期合计比标称金额' + ('少 ' if gap > 0 else '多 ') + _usd(abs(gap)))
        if references:
            parts.append('扣损条款另提 ' + ' / '.join(map(_usd, sorted(references))))
        if len(plans) > 1:
            parts.append('分期方案不一致')
        if debit and (upfront or unclear):
            parts.append('核实预付与工资代扣各占多少')
        elif exclude:
            parts.append('按工资代扣说明，首薪前不另计整笔押金')
        if conflict:
            parts.append('签前核对扣款明细和可退额，差额暂不计作额外收费')
    return result, '。'.join(parts)


def _laundry(text, locate, evidence):
    free = set()
    fees = set()
    for m in re.finditer(r'\b(?:(?:free|complimentary) (?:on[- ]?site )?laundry|laundry(?: facilities| services?)? (?:is |are )?(?:free|complimentary))\b', text):
        if re.search(r'\b(?:not|no) $', text[max(0, m.start()-6):m.start()]) or re.match(
                r' (?:soap|detergent|supplies|bag|tokens?|only|for the first)\b', text[m.end():]):
            continue
        free.update(locate(m.start(),m.end()))
    for m in re.finditer(rf'({_M}) *(?:/ *|per |a |each )?(wash(?:er)?|dry(?:er)?|laundry)\b|'
                         rf'\b(wash(?:er)?|dry(?:er)?|laundry) *(?:is |costs? |fee |on[- ]?site )?[:(=-]? *({_M})', text):
        value = _cash(m[1] or m[4])
        if not value or re.match(r' (?:soap|detergent|supplies|bag)\b', text[m.end():]):
            continue
        label = (m[2] or m[3])[:3]
        if label == 'lau' and re.match(r' (?:per )?(?:wash|washer)\b', text[m.end():]):
            label = 'was'
        fees.add((label, value, tuple(locate(m.start(),m.end()))))
    paid = {p for _,_,pg in fees for p in pg}
    if free:
        evidence.append(dict(kind='laundryFree', pages=sorted(free)))
    costs = {}
    for label,value,pg in sorted(fees):
        evidence.append(dict(kind='laundryFee', item=label, value=float(value), pages=list(pg)))
        costs.setdefault(label, set()).add(value)
    state = dict(freePages=sorted(free), paidPages=sorted(paid), conflict=bool(free and paid))
    if free and paid:
        price = '、'.join({'was':'洗衣', 'dry':'烘干', 'lau':'洗衣服务'}[k] + ' ' +
                         '/'.join(map(_usd, sorted(v))) for k,v in costs.items())
        return state, f'{_anchor(free)}写免费洗衣，{_anchor(paid)}另列{price}。请核实适用宿舍和收费。'
    return state, ''


_HOUSING = r'(?:housing|rent(?:al)?|lodging|accomm?odation)'
_BACK = r'(?:refund|rebate|reimbursement)'
_WEEK = r'(?:(?:for )?(?:each|every|per|a) (?:eligible |full |completed )?(?:week|wk)|weekly|/ *(?:week|wk))\b'
_REBATE = rf'\b(?:{_HOUSING} {_BACK}|{_BACK} (?:of|for|on) (?:(?:their|the|your) )?{_HOUSING})\b(?! (?:security )?deposit)'
_REBATE_PATTERNS = [
    rf'{_REBATE} *(?:(?:is|of|in the amount of|equall?ing|equal to|worth|will be) +)?[:=-]? *({_M}) *{_WEEK}',
    rf'({_M}) *{_WEEK} (?:in )?{_REBATE}',
    rf'({_M}) +{_REBATE} *{_WEEK}',
    rf'\bweekly {_REBATE} *(?:of |is |: *)?({_M})',
    rf'\b{_BACK} of ({_M}) *{_WEEK} (?:for|of|on) (?:your |their |the )?{_HOUSING}\b(?! deposit)',
    rf'{_REBATE} *{_WEEK} *(?:of |is |: *)?({_M})',
]
_NEGATIVE = r"\b(?:not eligible|ineligible|forfeit\w*|lose|loses|lost|not (?:be |to be |qualify|receive)|no longer|disqualified|no|won't|will not|not entitled)\b"


def _rebates(text, locate, evidence, lines, details):
    """Use explicit per-week amounts, including those mentioned only on forfeiture."""
    amounts, excluded, confirmed, pages = set(), set(), set(), set()
    for pattern in _REBATE_PATTERNS:
        for m in re.finditer(pattern, text):
            left = re.split(r'(?<=[.!?;]) ', text[max(0,m.start()-175):m.start()])[-1]
            right = re.split(r'(?<=[.!?;]) ', text[m.end():m.end()+85])[0]
            if (re.search(r'\b(?:after|net of|less|minus|after the) *$', left)
                    or re.match(r' *(?:per (?:room|unit)|[-–] *\$)', right)):
                continue
            value = _cash(m[1])
            if not value:
                continue
            negative = bool(re.search(_NEGATIVE, left) or re.match(
                r' (?:is |will be |can be )?(?:not |forfeited|lost|unavailable)', right))
            (excluded if negative else confirmed).add(value)
            pg = locate(m.start(),m.end())
            pages.update(pg)
            amounts.add(value)
            evidence.append(dict(kind='weeklyRebate', value=float(value), exclusion=negative, pages=pg))
    if not amounts:
        return [], []
    multi = len(re.findall(_OPTION, text)) > 1
    gross, net = set(), set()
    for m in re.finditer(rf'({_M}) *{_WEEK}', text):
        left = re.split(r'(?<=[.!?;]) ', text[max(0,m.start()-90):m.start()])[-1]
        right = re.split(r'(?<=[.!?;]) ', text[m.end():m.end()+85])[0]
        if re.search(r'\b(?:per room|per unit|shared among|after subsidy)\b', left + right):
            continue
        if (re.match(rf' *\(? *after (?:the )?(?:{_HOUSING} )?{_BACK}', right)
                or re.search(r'\b(?:actual|effective|net) (?:amount of )?rent\b[^$]{0,30}$', left)
                or re.search(rf'after (?:the )?(?:{_HOUSING} )?{_BACK}[^$]{{0,30}}$', left)):
            target = net
        elif re.search(rf'\b{_HOUSING}(?: cost| fee)? *(?:is |will be |: *)?$', left) and not re.search(_BACK, left):
            target = gross
        else:
            continue
        value = _cash(m[1])
        target.add(value)
        pg = locate(m.start(),m.end())
        pages.update(pg)
        evidence.append(dict(kind='netRent' if target is net else 'grossRent', value=float(value), pages=pg))
    conflict = len(amounts) > 1
    parts = ['住宿周返款列 ' + ' / '.join(map(_usd, sorted(amounts)))]
    only_loss = excluded - confirmed
    if only_loss:
        parts.append('其中 ' + ' / '.join(map(_usd, sorted(only_loss))) + ' 仅在失去资格的条款中出现')
    if multi:
        parts.append('疑有多套住宿，先分房源核对，暂不合并')
    elif len(gross) == len(net) == 1:
        base, final = _one(gross), _one(net)
        diff = base - final
        if diff > 0:
            parts.append(f'原周租 {_usd(base)} 减返款后周租 {_usd(final)}，差 {_usd(diff)}')
        conflict |= amounts != {diff}
    if conflict and not multi:
        parts.append('返款数字存在差异，请书面核实资格、适用周数及到账日')
    parts.append('返款与押金分开，暂按原租金备款，不重复抵扣')
    line = _anchor(pages) + ' · ' + '。'.join(parts) + '。'
    lines.append(line)
    if (conflict or only_loss) and not multi:
        details.append(dict(code='weekly_rebate_conflict' if conflict else 'weekly_rebate_exclusion',
                            message=line, pages=sorted(pages)))
    return ([], []) if multi else (list(map(float, sorted(amounts))), list(map(float, sorted(only_loss))))


def check(pages):
    """Source pages are one-based in the output. No text is exported."""
    text, locate = _document(pages)
    evidence, lines, details = [], [], []
    deposit, summary = _deposits(text, locate, evidence)
    if summary:
        line = _anchor(deposit['pages']) + ' · ' + summary + '。'
        lines.append(line)
        if deposit['conflict']:
            details.append(dict(code='deposit_schedule_conflict', message=line, pages=deposit['pages']))
    laundry, line = _laundry(text, locate, evidence)
    if line:
        lines.append(line)
        details.append(dict(code='laundry_conflict', message=line, pages=sorted(set(laundry['freePages'] + laundry['paidPages']))))
    weekly, lost = _rebates(text, locate, evidence, lines, details)
    return dict(lines=lines, issues=[i['message'] for i in details], issueDetails=details,
                deposit=deposit, laundry=laundry, evidence=evidence,
                weeklyRebates=weekly, weeklyRebateExclusions=lost)
