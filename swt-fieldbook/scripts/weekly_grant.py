"""Side calculations for ordinary per-person weekly rent. Never edit the budget."""
from decimal import Decimal, InvalidOperation
import re
import unicodedata

_HOUSE = r'\b(?:rent(?:al)?|housing|lodging|accommodations?)\b'
_ACTOR = r'\b(?:employer|host(?: company)?|company|resort|hotel|we)\b'
_ACTION = r'(?:contribut\w*|cover\w*|subsidiz\w*|subsidis\w*|pay(?:s|ing)?(?!roll)|prepay\w*|advance\w*|reimburs\w*|waiv\w*|refund\w*|credit\w*)\b'
_GRANT = r'\b(?:subsid(?:y|ies|ized|ised)|stipend|allowance|credit|discount|waiver|reimbursement|contribution|grant)\b'
_WEEK = r'(?:\bweekly\b|(?:/ *|\b(?:per|a|each|every) +)(?:week|wk)\b)'
_FIRST = r'\b(?:first|1st|initial) (?:one |1 )?week\b|\bweek (?:one|1)\b'
_MONEY = re.compile(r'(?:usd *\$?|\$) *(\d{1,3}(?:,\d{3})+|\d{1,6})(\.\d{1,2})?(?![\d,]\d|\d)')
_NET = (r'\b(?:after (?:the |an? |employer |company |weekly |housing |rent |\$[\d.]+ )*(?:subsid\w*|credit|discount|contribution)|'
        r'net (?:rent|cost|of)|already (?:included|discounted|subsidized|applied|deducted|reflected)|'
        r'(?:includes?|including|reflects?|less|with) .{0,42}(?:subsid\w*|credit|discount|contribution)|'
        r'(?:subsid\w*|credit|discount|contribution).{0,40}(?:included|reflected|factored in)|subsidized (?:rent|rate|housing))\b')
_ADVANCE = r'\b(?:advance\w*|loan|repay\w*|repaid|pay (?:it |us |this )?back|deduct\w*|withheld|recoup\w*)\b'
_CONDITION = r'\b(?:if|unless|must complete|finish(?:ing|es)?|upon|contingent|conditional|subject to|provided that|must (?:stay|work|finish)|completion|complet(?:e|es|ing)|end of (?:the |your )?(?:season|contract|program))\b'
_AMBIG = (r'\b(?:may|might|can|could|up to|approximately|eligible|possible|potential|partial\w*|'
          r'bi[ -]?weekly|monthly|daily|per (?:room|unit|paycheck|pay period|month)|shared|split|'
          r'(?:first|last|next|for|over) (?:\w+ )?weeks|last week|first month|starting|until|only for|during|or|between|'
          r'payroll|deposit|meals?|travel|uniform|bonus|transportation|utilities)\b|%')
_FOLLOW = r"^(?:(?:you|students?|employees?|participants?|it|this|the (?:amount|subsidy|credit)) (?:will |must |is |are |be |only |also |have to )*)?(?:repay|pay (?:it |us )?back|deduct|repaid|withheld|if |upon |contingent|subject to|only if |provided that |(?:must )?complete|already )"


def _number(value):
    try:
        n = Decimal(str(value))
        return n if n.is_finite() and 0 < n <= 1000000 else None
    except InvalidOperation:
        return None


def _usd(n):
    return '$' + f'{n:.2f}'.removesuffix('.00')


def _clauses(text):
    for page, raw in enumerate(text.split('\f'), 1):
        raw = unicodedata.normalize('NFKC', raw).lower().replace('’', "'")
        for part in re.split(r'(?<=[.!?;])\s+|\n(?=[ \t]*(?:housing|rent|weekly rent|the employer|employer|company|host company|you must)\b)', raw):
            part = ' '.join(part.split())
            if part:
                yield page, part


def _candidate(line):
    if not re.search(_HOUSE, line) or re.search(r'\b(?:housing|rent(?:al)?) (?:security )?deposit\b', line):
        return False
    if re.search(r"\b(?:no|not|never|doesn't|won't|will not)\b.{0,24}(?:"+_GRANT+'|'+_ACTION+r'|free)', line):
        return False
    if re.search(r'\b(?:credit card|meal (?:allowance|credit|subsidy)|transportation (?:allowance|subsidy))\b', line):
        return False
    if re.search(_GRANT, line) or (re.search(_FIRST, line) and re.search(r'\b(?:free|waived|covered|complimentary)\b', line)):
        return True
    return bool(re.search(_ACTOR + r"(?:'s)? (?:(?:also|will|shall|can|may|might|directly|agrees to) )*" + _ACTION, line)
                or re.search(r'\b(?:paid|covered|reimbursed|subsidized) (?:for )?by (?:the )?'+_ACTOR, line))


def analyze(text, fields, data):
    """Emit evidence of grants separately from contractual rent and cash requirements."""
    rows = list(_clauses(text))
    hits, pages, net_pages = set(), set(), set()
    for i, (page, line) in enumerate(rows):
        if (i and rows[i-1][0] == page and re.search(_HOUSE, rows[i-1][1]) and
                re.fullmatch(r"(?:the )?(?:first|1st) week (?:is )?(?:free|waived|complimentary)[.!]?", line)):
            line = 'housing ' + line
        if re.search(_NET, line) and re.search(_HOUSE, line) and not re.search(r'\bcredit card\b', line):
            net_pages.add(page)
        if not _candidate(line):
            continue
        pages.add(page)
        if i + 1 < len(rows) and re.match(_FOLLOW, rows[i + 1][1]):
            pages.add(rows[i + 1][0])
            line += ' ' + rows[i + 1][1]
        hits.add(line)
    if not hits and not net_pages:
        return []

    def result(message):
        return [dict(code='weekly_grant', pages=sorted(pages | net_pages), message=message)]

    if net_pages:
        return result('租金可能已含补贴或为减免后报价，按原报价保留，核实补贴前金额，避免重复扣减。')
    if len(hits) != 1:
        return result('有多处住宿补助条款，需核实是否同一笔及能否叠加，暂不冲减周租。')
    line = hits.pop()
    line = re.sub(r"\b(?:not (?:be )?(?:deducted|repaid)|no repayment (?:is )?required)\b", '', line)
    amounts = [_number(m[1].replace(',', '') + (m[2] or '')) for m in _MONEY.finditer(line)]
    quoted = _usd(amounts[0]) if len(amounts) == 1 and amounts[0] else ''
    if re.search(_ADVANCE, line):
        return result(f'住宿款 {quoted} 可能为雇主代垫或需从工资扣回，请核对还款日期，未按减免处理。')
    if re.search(_CONDITION, line):
        return result(f'住宿补贴或报销 {quoted} 附条件，先按全额周租备款，核实履约要求和到账日，未提前抵扣。')
    if re.search(r'\b(?:reimburs\w*|refund\w*|pay you back)\b', line):
        return result(f'住宿报销 {quoted} 需核对凭证和到账日，先按全额周租备款，未提前抵扣。')
    rent = _number(data.get('rent'))
    stated = _number((fields or {}).get('rent'))
    first = bool(re.search(_FIRST, line))
    weekly = bool(re.search(_WEEK, line))
    waived = first and re.search(r'\b(?:free|waived|waives?|covered|covers?|complimentary|pay(?:s)?(?: for)?|paid)\b', line)
    grant = amounts[0] if len(amounts) == 1 else rent if not amounts and waived else None
    if (not rent or (stated and rent != stated) or not grant or grant > rent or
            (not first and not weekly) or re.search(_AMBIG, line) or
            (not first and rent == grant) or (first and weekly and grant == rent and not waived)):
        return result(f'发现住宿补助线索{quoted}，需核实原始每人周租、适用周数、补贴金额及是否已含在报价内，暂不扣减。')
    net = rent - grant
    message = f'独立试算，假设每人原周租 {_usd(rent)} 尚未扣除补贴且无需偿还。'
    if first:
        message += f'仅首周减免 {_usd(grant)}，首周自付 {_usd(net)}，之后每周仍付 {_usd(rent)}。'
    else:
        message += f'每周补贴 {_usd(grant)}，减免后每周自付 {_usd(net)}。'
    weeks = _number(data.get('weeks'))
    if weeks and weeks == int(weeks) and weeks <= 52:
        cost = rent * weeks - grant * (1 if first else weeks)
        message += f'若实际计租 {int(weeks)} 周，原租合计 {_usd(rent * weeks)}，减免后 {_usd(cost)}。'
    return result(message + '未改写预算，到账前保留全额备款。')
