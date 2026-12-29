"""Offline SWT housing evidence. Only numbers, normalized dates and page numbers leave this module."""
import calendar
import datetime
import re
from decimal import Decimal
from terms import waived
import installments as rent_plans

RENT = r'\b(?:rent(?:al)?s?|housing|accomm?odations?|lodging|lease|room and board)\b'
TERM = r'\b(?:season(?:al)?|summer|full term|entire term|contract(?: term)?|lease term|per lease|(?:entire|full|duration of (?:the |your )?|length of (?:the |your )?) ?(?:program|stay|lease|contract|employment))\b'
DEPOSIT = r'\b(?:(?:security|housing|rental|damage|refundable|room) ){0,3}deposit\b'
ARRIVE = r'\b(?:arrival|arrive|move[ -]?in|check[ -]?in|moving in)\b'
OPTION = re.compile(r'^(?:(?:employee )?(?:accomm?odations?|housing|lodging|rental|room) +)?(?:option|choice|alternative) *(?:[:#]|\d+\b|[a-z]\b)')
ROOM = r'(?:(?:\bper |\bfor (?:the |an? )?(?:whole |entire )?|/\s*)(?:room|apartment|house|unit|cabin)|whole (?:room|house)|shared (?:between|among)|split (?:by|between|among))\b'
PERSON = r'(?:\bper |\beach |\bfor each |/\s*)(?:employee|student|person|participant|tenant|bed|occupant)\b'
NUMBER = re.compile(r'(?<![\w./])(?P<currency>usd *\$? *|\$ *)?(?P<n>\d{1,3}(?:,\d{3})+|\d{1,6})(?P<cents>\.\d{1,2})?(?!\w|[.,/]\d)')
MONTH = '|'.join(m.lower() for m in [*calendar.month_name, *calendar.month_abbr, 'Sept'] if m)
DATE = re.compile(rf'(?<![\d$])(?:\d{{4}}-\d{{1,2}}-\d{{1,2}}|\d{{1,2}}/\d{{1,2}}(?:/\d{{2,4}})?|\d{{2}}-\d{{2}}(?:-\d{{2,4}})?|(?:{MONTH})\.? +\d{{1,2}}(?:st|nd|rd|th)?(?:,? +\d{{4}}\b)?)(?!\d|\.\d)')
PERIOD = r'(?:\b(?:weekly|monthly|nightly|daily|biweekly)|(?:\bper |\ba |\beach |/ *)(?:week|month|day|night|paycheck|wk|pay period))\b'


def _date(token, year):
    parts = re.split('[ /,-]+', token.replace('.', ''))
    if parts[0].isalpha():
        parts[0] = str([m.lower() for m in calendar.month_abbr].index(parts[0][:3]))
        parts[1] = re.sub('[a-z]+', '', parts[1])
    if len(parts[0]) == 4:
        parts = parts[1:] + parts[:1]
    month, day = map(int, parts[:2])
    year = int(parts[2]) if len(parts) > 2 else year
    if year and year < 100:
        year += 2000
    try:
        iso = datetime.date(year or 2000, month, day).isoformat()
        return iso if year else iso[5:]
    except ValueError:
        return 'unknown'


def _lines(text):
    for page, raw in enumerate(text.split('\f'), 1):
        rows = [' '.join(s.lower().split()) for s in raw.replace('–','-').replace('—','-').splitlines()]
        pending = ''
        for idx, s in enumerate(rows):
            if not s or (idx < 2 and re.fullmatch(r'\d+ */ *\d+', s)):
                continue
            if pending:
                if not OPTION.search(s) and (re.search(r'(?:\b(?:is|of|due|on|by|for|the|usd|and|payable|up to)|\$|:)$', pending)
                        or re.match(r'^(?:is |for (?:the |your )?|due |upon |per |on arrival)', s)
                        or (not NUMBER.search(pending) and re.match(r'^(?:\$|usd |\d+\b)', s))
                        or (DATE.fullmatch(pending) and re.match(r'^(?:\$|usd |\d+\b)', s))
                        or (NUMBER.fullmatch(pending) and re.match(DEPOSIT, s))
                        or (re.search(TERM, pending) and NUMBER.search(pending) and re.fullmatch(RENT+r'(?: (?:fees?|costs?))?:',s))):
                    s = pending + ' ' + s
                else:
                    yield page, pending
            pending = s
        if pending:
            yield page, pending


def _amount(m):
    return Decimal((m['n'] + (m['cents'] or '')).replace(',', ''))


def _scan(rows, year):
    totals, deposits, payments, upfront, weekly, pages = set(), [], [], [], set(), set()
    basis, flags, daily = set(), set(), set()
    active = False
    for p, row in rows:
        for line in re.split(r'(?<=[.?!;]) +', re.sub(rf'\b({MONTH})\.(?= \d)', r'\1', row)):
            housing = re.search(RENT, line)
            if housing:
                active = True
            if not active and not re.search(DEPOSIT, line):
                continue
            if rent_plans.grant_only(line):
                continue
            if re.search(r'\b(?:install?ments?|payments?|deductions?)\b',line) and re.search(ROOM,line) and not re.search(PERSON,line):
                flags.add('room')
                pages.add(p)
            if re.search(r'\b(?:uniforms?|transportation|commute|wages?|airport|bonus|airfare|meals?|training|bicycle|bike|tips?|hourly|equipment|visa)\b', line) and not housing:
                continue
            if re.search(r'\b(?:address|arrival instructions|after.hours accommodation|ds.?2019|airport|hostel|taxi|uber|cab|program fee|climate|direct deposit)\b', line):
                continue
            if re.search(r'\b(?:rent|housing) total due (?:on|upon|at) (?:arrival|check.in|move.in)\b', line):
                continue
            dates = [(m.start(), _date(m[0], year)) for m in DATE.finditer(line)]
            dates.extend((m.start(), 'arrival') for m in re.finditer(ARRIVE, line)
                         if not re.search(r'\b(?:before|prior to|after|days? of) (?:your )?$', line[:m.start()]))
            dates.sort()
            if waived(line):
                deposits.append((Decimal(0),'unknown'))
                pages.add(p)
            # An explicit single amount can govern several distinct dates. Require
            # one date per installment and still verify the sum against the lease.
            plan = re.search(r'\b(\d{1,2}|two|three|four|five|six) (?:equal )?(?:rent )?(?:install?ments|payments) of (?:usd\s*|\$)\s*([\d,]+(?:\.\d{1,2})?)\b',line)
            if plan and not re.search(r'\b(?:deposit|fees?|uniform|equipment|bonus|up to|or less)\b',line):
                count = int(plan[1]) if plan[1].isdigit() else ('two','three','four','five','six').index(plan[1])+2
                tokens = [d for pos,d in dates if pos>=plan.end()]
                if len(set(tokens))==len(tokens)==count and 'unknown' not in tokens:
                    value = Decimal(plan[2].replace(',',''))
                    if 0 < value <= 1000000:
                        payments.extend((d,value,p) for d in tokens)
                        pages.add(p)
                        line = line[:plan.start()]
                        dates = [(pos,d) for pos,d in dates if pos<plan.start()]
            line = DATE.sub(lambda m: ' ' * len(m[0]), line)
            values = list(NUMBER.finditer(line))
            for i, m in enumerate(values):
                value = _amount(m)
                left = line[values[i-1].end() if i else 0:m.start()].rstrip()
                right = line[m.end():values[i+1].start() if i+1 < len(values) else None].lstrip()
                if i:
                    # A colon/comma after the total starts a new installment.
                    left = re.split(r'[,;:](?=\s*$)', left)[-1].strip()
                if not m['currency'] and (re.match(r'(?:%|(?:days?|weeks?|months?|hours?|people|payments?|install?ments?|bedrooms?|miles?|students?)\b)', right)
                        or re.search(r'(?:#|option|install?ment|payment) *$', left) and right.startswith(':')
                        or value >= 10000):
                    continue
                if not m['currency']:
                    if (value < 20 and value != 0 or re.search(r'(?:summer|season) *$', left) and 1900 <= value <= 2100):
                        continue
                    if not (re.search(r'(?:rent|cost|fee|deposit|housing|lease|install?ment|payment|total|season|summer|program|contract|term|room|person|stay|due|arrival|move.in)(?: +(?:is|of|will be|due|on|by|at|payable|per +person|for the season|for the summer))* *[:=-]?$', left)
                            or re.fullmatch(r'[ .,:*-]*', left) and (dates or re.match(r'(?:rent|per |for |upon |at |due |security |deposit|housing)', right))):
                        continue
                    if re.match(r'(?:[a-z] |am\b|pm\b|: *\d|[-/] *\d)', right):
                        continue
                prefix = re.search(DEPOSIT + r'(?: (?:of|is|will be|amount|required|fee|due|costs?|payment|on|by|upon arrival|at move-in|refundable))* *[:=\-]?$', left)
                suffix = re.match(r'^(?:for (?:the )?)?' + DEPOSIT, right)
                dep = prefix or (suffix and not re.search(r'(?:rent|rental|payment) *(?:of)?$', left))
                if dep:
                    if suffix and re.search(r'\b(?:return|refund|repay|release) (?:the |your |a )?$',left+' '):
                        continue
                    if waived(line):
                        continue
                    due = 'unknown'
                    near_dates = [d for pos, d in dates if m.end() <= pos < (values[i+1].start() if i+1 < len(values) else len(line))]
                    if near_dates:
                        due = near_dates[0]
                    elif len(dates) == 1 and (not i or dates[0][0] < values[0].start() or dates[0][0] >= m.end()):
                        due = dates[0][1]
                    deposits.append((value, due))
                    pages.add(p)
                    continue
                total = (housing and (re.search(TERM, left + ' ' + right)
                         or re.search(r'\b(?:total (?:cost of |seasonal |housing |rental )?(?:rent|lease|housing|cost|amount|fee|lodging)|(?:rent|housing|lease|rental) total)\b', left)
                         or re.match(r'(?:total rent|in total)', right)))
                periodic = re.search(PERIOD, right) or re.search(PERIOD, left)
                if re.search(r'(?:fee|deposit|discount|refund|fine)\b', left) and not total and not re.search(r'\brent\b', left + ' ' + right):
                    continue
                if re.search(r'refunded|refundable portion|one.time fee|admin(?:istrative)? fee|wifi fee', right):
                    continue
                if periodic and housing and not re.search(r'\b(?:total|flat|fixed|one.time)\b', left):
                    if re.search(r'\brefunded\b|increase by', line):
                        continue
                    if re.search(r'\b(?:week|wk|weekly)\b', periodic[0]):
                        weekly.add(value)
                    elif re.search(r'\b(?:day|daily|night|nightly)\b', periodic[0]):
                        daily.add(value)
                    else:
                        flags.add('period')
                    if re.search(ROOM, line) and not re.search(PERSON, line):
                        flags.add('room')
                    pages.add(p)
                    continue
                if total and not re.search(r'(?:install?ment|initial|first|balance|remaining|refund|deposit|deduct|discount)\b', left):
                    pages.add(p)
                    if re.search(r'\b(?:from|up to|approximately|between|about|around|estimated|minimum|maximum)\b', left) or re.match(r'[-–]|to\b', right):
                        flags.add('range')
                        continue
                    if periodic:
                        flags.add('mixed')
                    if re.search(DEPOSIT, line) and re.search(r'\binclud(?:es?|ed|ing)|\bincl\b|\bwith deposit', line):
                        flags.add('inclusive')
                    if re.search(PERSON, line):
                        basis.add('person')
                    elif re.search(ROOM, line):
                        basis.add('room')
                        flags.add('room')
                    totals.add(value)
                    continue
                if not (dates or re.search(r'(?:rent payment|install?ment|first rent)', left)):
                    continue
                if not (m['currency'] or housing or value >= 20) or re.search(r'refunded|late fee|cleaning|penalt|discount', line):
                    continue
                # A dated installment may carry a week number, not the word
                # "rent". Require an existing rent total, a date and a currency
                # amount, and accept only an explicit week annotation.
                week_note = (totals and dates and m['currency'] and
                             re.fullmatch(r'[ :,-]*(?:(?:at )?(?:the )?(?:start|beginning|end) of )?'
                                          r'[(]?week *#? *[1-9]\d?[)]?\.?',line[m.end():].strip()) and
                             not re.search(r'[a-z]',line[:m.start()]))
                if not housing and not week_note and not re.search(r'\b(?:pay|due|payment|install?ment|arrival|move.in)\b', line) and re.search(r'[a-z]{2,}',re.sub('usd','',line)):
                    continue
                if re.search(r'\b(?:total|combined|altogether)\b', left) or (len(values)==1 and re.search(DEPOSIT, line)):
                    if any(d == 'arrival' for _, d in dates):
                        upfront.append(value)
                    continue
                before = [d for pos, d in dates if (values[i-1].end() if i else 0) <= pos < m.start()]
                after = [d for pos, d in dates if m.end() <= pos < (values[i+1].start() if i+1 < len(values) else len(line))]
                due = (before[-1] if before and dates[0][0] < values[0].start() else
                       after[0] if after else dates[-1][1] if len(set(d for _, d in dates)) == 1 else 'unknown')
                if value > 0:
                    payments.append((due, value, p))
                    pages.add(p)
    return totals, deposits, payments, upfront, weekly, pages, basis, flags, daily


def _single(items):
    unique = set(items)
    return next(iter(unique)) if len(unique) == 1 else None


def _when(due):
    return {'arrival': '入住', 'unknown': '日期待核'}.get(due, due)


def _recurring(rows, fields, weekly, flags, pages):
    """Only reconcile an explicit multi-week charge with a separate weekly quote."""
    by_amount={}
    weeks=r'(?:every |per |each |/ *)(two|three|four|[234])[ -]weeks?\b'
    for page,row in rows:
        for line in re.split(r'(?<=[.!?;]) +',row):
            if not re.search(RENT,line) or not re.search(weeks,line):
                continue
            if re.search(r'\b(?:per week|each week|every (?:mon|tues|wednes|thurs|fri|satur|sun)day)\b',line) and re.search(weeks,line).start()<re.search(RENT,line).start():
                continue
            flags.add('period')
            pages.add(page)
            if re.search(ROOM+r'|\b(?:monthly|per month|day|deposit|bonus|refund\w*|discount\w*|first|last|up to|from \$|between|total|subsid\w*|only|not|cannot|initial|advance)\b',line):
                return None
            matches=[m for m in NUMBER.finditer(line) if m['currency']]
            span=re.search(weeks,line)
            if len(matches)!=1 or len(re.findall(weeks,line))!=1:
                return None
            n={'two':2,'three':3,'four':4}.get(span[1]) or int(span[1])
            amt=_amount(matches[0])
            deduct=bool(re.search(r'\b(?:deduct\w*|withheld|withhold\w*)\b',line) and re.search(r'\b(?:paychecks?|pay checks?|payroll|pay|wages?)\b',line))
            by_amount.setdefault((n,amt,deduct),set()).add(page)
    value=fields.get('rent')
    if not value or len(by_amount)!=1 or flags!={'period'}:
        return None
    (n,amt,payroll),where=next(iter(by_amount.items()))
    if amt!=n*Decimal(str(value)) or any(float(q)!=value for q in weekly):
        return None
    if any(re.search(RENT,line) and re.search(r'\$|\busd\b',line) and re.search(r'\b(?:monthly|per month|per day|daily|nightly|per night|every other week)\b',line) for _,line in rows):
        return None
    flags.discard('period')
    return dict(weeks=n,amount=float(amt),weekly=value,payroll=payroll,pages=sorted(where))


def parse(text, fields, terms):
    """Keep alternatives separate. Never multiply a fixed lease by the weeks worked."""
    fields = fields or {}
    year = fields.get('year')
    year = int(year) if str(year).isdigit() and 1900 <= int(year) <= 2200 else None
    groups, seen, pages = [[]], {}, set()
    for p, row in _lines(text):
        for segment in re.split(r'(?<=[.;]) +(?='+OPTION.pattern[1:]+r')',row):
            if OPTION.search(segment):
                groups.append([])
            groups[-1].append((p, segment))
    issues, options, lines, weekly = [], [], [], set()
    plans, reconciled, open_options = [], set(), set()
    observed_deposits = []
    cycle = None
    rent_terms = [t for t in terms or [] if t.get('key') == 'rent']

    def issue(code, message, where):
        for record in issues:
            if (record['code'],record['message']) == (code,message):
                record['pages'] = sorted(set(record['pages']).union(where))
                return
        issues.append(dict(code=code, message=message, pages=sorted(where)))

    for page, page_text in enumerate(text.split('\f'), 1):
        flat = ' '.join(page_text.lower().split())
        for deadline in re.finditer(r'\b(?:vacate|move out|leave (?:the |your )?(?:housing|dorm|apartment))\b[^.]{0,60}?\bwithin (\d{1,3}) (hours?|days?)\b', flat):
            unit = '小时' if deadline[2].startswith('hour') else '天'
            issue('lease_exit', f'文件列出 {int(deadline[1])} {unit}内搬离的期限，核实触发条件、备用住处和押金结算。', [page])

    for group_index, rows in enumerate(groups):
        totals, deposits, pays, upfront, rates, pp, basis, flags, daily = _scan(rows, year)
        schedules = rent_plans.scan(rows, totals, bool(flags & {'room','range','inclusive','mixed'}))
        if (len(groups)==1 or len(groups)==2 and group_index==1 and not options) and not totals and not schedules and not pays and not daily:
            cycle=_recurring(rows,fields,rates,flags,pp)
            if cycle:
                issue('rent_cycle',f"每 {cycle['weeks']} 周收一次 "+f"${cycle['amount']:g}，与周费栏相符。预算仅作周均摊，另核实实际扣款日、首末周和提前离职是否按天折算。",cycle['pages'])
        plan = schedules[0] if len(schedules)==1 else None
        if schedules:
            for schedule in schedules:
                pp.update(schedule['pages'])
            if plan and plan['period'] in ('month','paycheck'):
                flags.discard('period')
            if plan and not plan['conflict'] and not flags:
                # Normalize explicit rent installments, never add both weekly
                # deductions and the fixed charge. Preserve unrelated quotes.
                totals = {Decimal(str(plan['personal']))}
                reconciled.update(float(x) for x in (plan['amount'], plan['stated'], plan['average'],plan['subsidyPerPeriod'])
                                  if x is not None)
            else:
                flags.add('mixed')
            if plan and plan['timingConflict']:
                issue('lease_deposit_due','押金付款时点不一致，确认是否抵达前预付。', pp)
                deposits = [(v,'unknown') for v,d in deposits]
            if plan:
                pays = [(d,v,p) for d,v,p in pays if d!='unknown' or float(v)!=plan['amount']]
        elif group_index and rates and not totals:
            open_options.update(pp)
        observed_deposits.extend(deposits)
        if daily:
            quoted = set(rates)
            if fields.get('rent') is not None:
                quoted.add(Decimal(str(fields['rent'])))
            if len(quoted) == 1 and {d * 7 for d in daily} == quoted and 'room' not in flags:
                issue('lease_daily', '明示周租与日费乘七相符，按周租计一次。核对首末周是否按日结算。', pp)
            else:
                flags.add('period')
        weekly.update(rates)
        pages.update(pp)
        installments = any(re.search(r'\b(?:install?ments?|rent(?:al)? payment schedule|housing payment schedule)\b', r)
                           and not re.search(r'\b(?:wages?|uniform|deposit|bonus)\b', r) for _,r in rows)
        if not (totals or flags or (pays and installments)):
            continue
        if (not totals and flags and flags <= {'room','period'} and fields.get('rent') is None
                and not installments and not (rates and 'period' in flags) and rent_terms):
            # The existing terms module keeps the original non-weekly or shared unit.
            # Preserve this evidence when it has already withheld a weekly rate.
            issue('lease_unit', '核实非周计费或整房报价的单位及个人应付额。', pp)
            continue
        total = _single(totals)
        dep = _single(v for v, d in deposits)
        dep_due = _single(d for v, d in deposits if d != 'unknown') or 'unknown'
        if 'room' in flags:
            issue('lease_room', '整间或整套报价，需确认每人份额，不按床位数平摊。', pp)
        if 'period' in flags:
            issue('lease_period', '发现非周计费周期，核实计费天数和每人金额。', pp)
            if rates or fields.get('rent') is not None:
                flags.add('mixed')
        if len(totals) > 1 or flags & {'mixed','range','inclusive'}:
            issue('lease_conflict', '总租、计费周期、范围或押金口径不唯一，核实纯租金。', pp)
        if flags:
            total = None
        if len(set(v for v,d in deposits)) > 1:
            dep_due = 'unknown'
            issue('lease_deposit', '押金金额不一致或分期，核实每笔金额和付款时间。', pp)
        if dep and dep_due == 'unknown' and not (plan and plan['timingConflict']):
            issue('lease_deposit_due', '押金到期日待确认，不能假设入住当天支付。', pp)
        distinct = {}
        for d, v, p in pays:
            distinct.setdefault((d,v), p)
        payments = [dict(due=d, amount=float(v), page=p) for (d,v),p in distinct.items()]
        paid = sum((v for d,v in distinct), Decimal(0))
        complete = bool(total and paid==total and all(d!='unknown' for d,v in distinct)
                        and len({d for d,v in distinct})==len(distinct))
        if upfront and (dep is None or dep_due != 'arrival' or
                {dep + sum(v for d,v in distinct if d=='arrival')} != set(upfront)):
            issue('lease_arrival', '入住合计与租金、押金未能核对，勿重复计入。', pp)
            complete = False
        if total and not complete:
            issue('lease_schedule', '分期与总租未核齐或日期不明，不能据此推算付款日。', pp)
        signature = tuple(tuple((k,v) for k,v in s.items() if k not in ('pages','lines')) for s in schedules)
        fingerprint = (total,dep,dep_due,tuple(distinct),complete,tuple(sorted(basis)),signature)
        if fingerprint in seen:
            idx = seen[fingerprint]
            options[idx]['pages'] = sorted(set(options[idx]['pages']).union(pp))
            existing = [s for s in plans if s['option']==idx+1]
            for prev, duplicate in zip(existing,schedules):
                prev['pages'] = sorted(set(prev['pages']).union(duplicate['pages']))
                prefix = '第'+'、'.join(map(str,prev['pages']))+'页，'
                prev['lines'] = [prefix+line.partition('页，')[2] for line in prev['lines']]
            continue
        seen[fingerprint] = len(options)
        for schedule in schedules:
            schedule['option'] = len(options)+1
            plans.append(schedule)
        options.append(dict(pages=sorted(pp), total=float(total) if total is not None else None,
                            deposit=float(dep) if dep is not None else None, depositDue=dep_due,
                            basis=_single(basis) or 'unknown', payments=payments, paidTotal=float(paid),
                            complete=complete))
    total = _single(o['total'] for o in options)
    if plans and open_options:
        issue('lease_conflict','另一个住宿选项按周收费，需先确认本人房源，不能套用其他方案的分期。',pages)
        total = None
    deposit = _single(o['deposit'] for o in options)
    deposit_due = _single(o['depositDue'] for o in options) or 'unknown'
    if not options and fields.get('deposit') is not None:
        deposit = fields['deposit']
        matched = {date for amount,date in observed_deposits
                   if date!='unknown' and amount==Decimal(str(deposit))}
        if len(matched)>1:
            issue('lease_deposit_due', '押金付款时间前后不一致，向本人房源核对。', pages)
        deposit_due = _single(matched) or 'unknown'
        if deposit and deposit_due!='unknown':
            lines.append('押金 '+f'${deposit:g}'+'，'+_when(deposit_due)+'支付。退还条件和时间另核。')
    rent = fields.get('rent')
    if options:
        for quote in rent_terms:
            if quote.get('unit') == 'USD/week' and quote.get('value') is not None:
                weekly.add(quote['value'])
                if quote.get('page'):
                    pages.add(quote['page'])
    if total is not None and (any(float(x) != total and float(x) not in reconciled for x in weekly)
                              or (rent not in (None,total) and rent not in reconciled)):
        issue('lease_conflict', '周租与整季金额同时出现，确认实际适用计费方式。', pages)
        total = None
    if total is not None:
        mode = 'season'
        if len(options)>1:
            issue('lease_dates', '多套住宿方案需分别核对日期及押金，不可叠加付款。', pages)
        if rent == total or total in weekly:
            issue('lease_weekly', '表格周费与合同总租同额，按整季金额一次计成本，签前核实。', pages)
    elif options:
        mode = 'conflict' if len(options)>1 or any(i['code']=='lease_conflict' for i in issues) else 'other'
        if len(options)>1 or not issues:
            issue('lease_conflict', '住宿选项或付款金额待确认，暂停周租推算。', pages)
    elif any(item['code']=='lease_unit' for item in issues):
        mode = 'other'
    else:
        mode = 'weekly' if weekly or rent is not None else 'none'
    for plan in plans:
        lines.extend(plan['lines'])
    for i,o in enumerate(options,1):
        page = '、'.join(map(str,o['pages']))
        name = '个人整季租金' if any(s['option']==i and s['subsidy'] for s in plans) else '合同总租'
        cost = '合同总租待核' if o['total'] is None else f"{name} ${o['total']:g}"
        dep = '押金待核' if o['deposit'] is None else f"押金 ${o['deposit']:g}（{_when(o['depositDue'])}）"
        schedule = '，'.join(f"{_when(a['due'])} ${a['amount']:g}（第{a['page']}页）" for a in o['payments'])
        lines.append(f"住宿选项 {i}（第{page}页）{cost}，{dep}。" + (f"租金付款记录为{schedule}。" if schedule else ''))
    return dict(mode=mode, total=total, deposit=deposit, depositDue=deposit_due, pages=sorted(pages),
                options=options, plans=plans, cycle=cycle, issues=issues, lines=lines, suppressWeekly=bool(options))
