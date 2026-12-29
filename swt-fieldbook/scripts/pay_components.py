"""Trace conditional compensation separately from the offer and the personal budget."""
import math
import re
from decimal import Decimal, ROUND_HALF_UP

CENT = Decimal('0.01')
TIP = 'https://www.dol.gov/agencies/whd/fact-sheets/15-tipped-employees-flsa'
BONUS = 'https://www.dol.gov/agencies/whd/fact-sheets/56c-bonuses'
COMM = 'https://www.law.cornell.edu/cfr/text/29/778.117'
SWT = 'https://www.ecfr.gov/current/title-22/chapter-I/subchapter-G/part-62/subpart-B/section-62.32'
PERCENT = r'(?<![\d.])(\d{1,3}(?:\.\d{1,2})?)\s*%'
SERVICE = r'\b(?:(?:automatic|auto|mandatory|compulsory|required|banquet)\s+)?service charges?\b|\b(?:automatic|auto|mandatory|compulsory|required)[ -]?(?:grat(?:uity|uities)?|tips?)\b|强制(?:小费|服务费)'
PATTERNS = {
    'service': SERVICE,
    'pool': r'\btips?[ -]?(?:pool\w*|share|out|split)\b|\b(?:tips?|gratuities) (?:are |will be )?(?:distributed (?:daily |weekly )?and )?(?:pooled|shared|split|divided)\b|\b(?:shared|pooled) tips?\b|小费(?:平分|分池|池|分摊)',
    'tip': r'\b(?:tips|gratuities|voluntary gratuity|tip credit|tipped position)\b|小费',
    'bonus': r'\b(?:bonus(?:es)?|incentive pay|completion award)\b|奖金',
    'commission': r'\b(?:commissions?(?!-free)|sales incentives?)\b|提成|佣金',
    'bundled': r'\b(?:includes?|including|inclusive of|incl\.?|with) (?:\w+ ){0,2}(?:tips?|gratuity|gratuities|service charges?|bonus(?:es)?|commissions?)\b|\b(?:tips|commission|bonus|service charge) (?:are |is )?included\b|(?<!不)含(?:小费|奖金|提成)',
}


def _amt(n):
    return n.quantize(CENT, rounding=ROUND_HALF_UP)


def _usd(n):
    return f'${_amt(n):,.2f}'


def _scan(texts):
    found = {}
    for page, raw in enumerate(texts.split('\f') if isinstance(texts, str) else texts, 1):
        body = ' '.join(raw.lower().split())
        # A template's weekly total cannot establish that the hourly rate includes tips.
        weekly = r'\b(?:estimated )?weekly (?:wages?|earnings|pay) (?:including|with|inclusive of) tips\b'
        if re.search(weekly, body):
            found.setdefault('weeklyBox', []).append(page)
            body = re.sub(weekly, ' ', body)
        if re.search(r'\btips? (?:are )?not included\b', body):
            found.setdefault('excluded', []).append(page)
        # Keep credentials and fees paid *by* staff out of the compensation signals.
        body = re.sub(r'\btips (?:or state equivalent|certifi\w*|training|card|class|course|permit|for travelers)\b|'
                      r'\b(?:does not include|not including|excluding|without) (?:commissions?|bonus|tips?|service charges?|gratuities)\b|'
                      r'\b(?:credit card|housing|laundry|internet|bank|processing|application|booking|administrative|utility) service charges?\b|'
                      r'\bno (?:tips|bonus|commissions?|service charge)\b(?! (?:are )?guaranteed)|'
                      r'\b(?:bonus|commissions?|tips|tipped position)\s*[?:]\s*no\b|'
                      r'\bno\s+tipped position\b|\bnon[- ](?:tipped|commissioned)\b', ' ', body)
        for quote in re.finditer(r'\btips? (?:can |may )?(?:average|range from) (?:about |around )?\$\s*(\d{1,3}(?:\.\d{1,2})?) (?:per |an )?hour\b',body):
            found.setdefault('tipEstimate',[]).append(dict(page=page,rate=float(quote[1])))
        if re.search(r'\btips are distributed daily and (?:divided|split|shared)\b',body):
            found.setdefault('dailyPool',[]).append(page)
        for key, pattern in PATTERNS.items():
            if re.search(pattern, body):
                found.setdefault(key, []).append(page)
        for kind, name in [('tipKeepPct', r'(?:your )?(?:cash |credit card |pooled )?tips'),
                           ('sharePct', r'(?:the )?service charges?')]:
            for m in re.finditer(r'\byou (?:will )?(?:keep|retain|receive|get) ' + PERCENT + r' of '+name+r'\b', body):
                if float(m[1]) <= 100:
                    found.setdefault(kind, []).append(dict(page=page, pct=float(m[1])))
        for label, pattern in [('chargePct', SERVICE), ('commissionPct', r'\b(?:sales )?commissions?\b')]:
            for expr in [PERCENT + r'\s*(?:' + pattern + ')',
                         '(?:' + pattern + r')\s*(?:(?:of|is|at)\s*|[:=]\s*)?' + PERCENT]:
                for m in re.finditer(expr, body):
                    # Avoid treating a neighbouring 8% tax or one end of a range as the fee.
                    if re.search(r'(\btax\s*[:=]?\s*|\d\s*%\s*(?:to|–|-)\s*)$', body[max(0,m.start()-20):m.start()]):
                        continue
                    if re.match(r'\s*(?:to|[-–—])\s*\d',body[m.end():]):
                        continue
                    pct = float(m[1])
                    if not 0 < pct <= 100:
                        continue
                    item = dict(page=page, pct=pct)
                    if item not in found.setdefault(label, []):
                        found[label].append(item)
    return found


def _inputs(context):
    x = context.get('payComponents', {})
    allowed = {'hours', 'overtimeHours', 'grossTips', 'tipKeepPct', 'retainedTips',
               'eligibleSales', 'chargePct', 'sharePct', 'servicePaid', 'commission', 'bonus', 'menuSource'}
    if not isinstance(x, dict) or set(x) - allowed:
        raise ValueError('按 references/pay-components.md 填写单周 payComponents。')
    for k, value in x.items():
        cap = 100 if k.endswith('Pct') else 168 if k in ('hours','overtimeHours') else 1000000
        if (type(value) not in (int, float) or not 0 <= value <= cap or not math.isfinite(value)
                or round(value, 2) != value):
            raise ValueError('请核对 payComponents.'+k+' 的数字、单位及范围。')
    if 'menuSource' in x and (type(x['menuSource']) != int or not 1 <= x['menuSource'] <= len(context.get('sources', []))):
        raise ValueError('menuSource 应指向从 1 开始的 sources 序号。')
    if x.get('hours') == 0 or ('overtimeHours' in x and x['overtimeHours'] > x.get('hours', -1)):
        raise ValueError('工时要大于零，加班工时不能超过总工时。')
    if ('retainedTips' in x and {'grossTips','tipKeepPct'} & set(x)
            or 'servicePaid' in x and {'eligibleSales','sharePct'} & set(x)):
        raise ValueError('请在本人留存金额和分摊推算之间择一，避免重复计入。')
    if 'menuSource' in x:
        source = context['sources'][x['menuSource']-1]
        if not isinstance(source, dict) or not source.get('url') or not source.get('title'):
            raise ValueError('menuSource 需要可核对的菜单来源。')
    return {k: Decimal(str(v)) for k, v in x.items()}


def _week(x, lines):
    """Use only explicit scenario inputs. No inference of a distribution from a menu."""
    scenario = {}
    if not x or set(x) <= {'menuSource'}:
        return scenario
    lines.append('以下单周假设独立于预算。剔除重叠项目，只算另付本人且未含在工资报价中的部分。')
    tip = x.get('retainedTips')
    if 'grossTips' in x and 'tipKeepPct' in x:
        tip = _amt(x['grossTips'] * x['tipKeepPct'] / 100)
        lines.append(f"自愿小费池 {_usd(x['grossTips'])} × 个人留存 {x['tipKeepPct']}%。")
    elif 'grossTips' in x or 'tipKeepPct' in x:
        lines.append('小费池总额或本人分配比例缺失，个人小费暂不推算。')
    if tip is not None:
        scenario['retainedTips'] = float(tip)
        lines.append(f'个人留存小费 {_usd(tip)}。另核抵扣资格和最低工资补差，不把全池再加一次。')
    service = x.get('servicePaid')
    if 'eligibleSales' in x and 'chargePct' in x:
        charge = _amt(x['eligibleSales'] * x['chargePct'] / 100)
        scenario['charged'] = float(charge)
        lines.append(f"符合条件的消费 {_usd(x['eligibleSales'])} × {x['chargePct']}% = 顾客支付服务费 {_usd(charge)}。")
        if 'sharePct' in x:
            service = _amt(charge*x['sharePct']/100)
            lines.append(f"仅假设其中 {x['sharePct']}% 直接分给本人。")
    if service is not None:
        scenario['servicePaid'] = float(service)
        lines.append(f'分给本人的服务费工资 {_usd(service)}，不能再算作自愿小费。')
    elif {'eligibleSales','chargePct','sharePct','menuSource'} & set(x):
        lines.append('个人分配依据不足，不从顾客账单推断个人收入。')
    for key, label in [('commission','本周提成'),('bonus','分摊到本周的计薪奖金')]:
        if key in x:
            scenario[key] = float(x[key])
            lines.append(f'{label} {_usd(x[key])}。')
    eligible = (service or Decimal(0)) + x.get('commission',0) + x.get('bonus',0)
    if eligible:
        scenario['includable'] = float(eligible)
        if 'overtimeHours' in x:
            uplift = eligible / x['hours']
            extra = _amt(uplift * x['overtimeHours'] / 2)
            scenario['additionalOT'] = float(extra)
            lines.append(f"假设无豁免，适用 1.5 倍且已付基础加班费。若上述 {_usd(eligible)} 均应计入该周正常工资率，"
                         f"额外加班溢价为 {_usd(eligible)} ÷ {x['hours']} 总小时 × {x['overtimeHours']} 加班小时 × 0.5 = {_usd(extra)}。"
                         '若工资单已付该差额，不再叠加。')
        else:
            lines.append('未确定该周总工时和适用的加班时数，暂不估算加班差额。')
    return scenario


def _compare(report, fields, lines, alerts, bundled):
    results = []
    for row in report.get('sourceCompare', {}).get('rows', []):
        diff = row.get('differences', {}).get('rate')
        if row.get('kind') != 'official' or not diff:
            continue
        old, new = (Decimal(str(diff[k])) for k in ('offer','source'))
        delta = new - old
        message = f'官网 {_usd(new)}/小时，附件 {_usd(old)}/小时。核对批次、班组、福利和同等美国员工待遇。'
        if message in alerts:
            continue
        alerts.append(message)
        result = dict(delta=float(delta), url=row.get('url'))
        if not bundled:
            hours = fields.get('hours')
            hours = Decimal(str(hours)) if hours and 0 < hours <= 40 else Decimal(40)
            weekly = delta * hours
            result.update(hours=float(hours), weekly=float(_amt(weekly)))
            direction = '多' if delta > 0 else '少'
            message += f'仅比较标价，假设同为 {hours} 个普通小时，官网每周{direction} {_usd(abs(weekly))}'
            weeks = report.get('seasonPath', {}).get('weeks')
            if type(weeks) is int and 0 < weeks <= 52:
                result['season'] = float(_amt(weekly * weeks))
                message += f'，{weeks} 周{direction} {_usd(abs(weekly * weeks))}'
            message += '。不可直接替换合同工资。'
        results.append(result)
        lines.append(message)
    return results


def analyze(texts, fields, context, report):
    x = _inputs(context)
    signals = _scan(texts)
    lines, alerts, links = [], [], []
    def link(title, url):
        if not any(v['url'] == url for v in links):
            links.append(dict(title=title, url=url))
    menus = list(report.get('employerEvidence', {}).get('menuSignals', []))
    if 'menuSource' in x:
        src = context['sources'][int(x['menuSource'])-1]
        if 'evidence' in src and (src['evidence'].get('kind')!='menu' or not any(v['url']==src['url'] for v in menus)):
            raise ValueError('指定的菜单未通过归属或适用期核查，请移除 menuSource 并单列资料限制。')
        if not any(v['url'] == src['url'] for v in menus):
            menus.append(dict(url=src['url'],title=src['title'],season=src.get('season')))
    for menu in menus:
        pct = menu.get('chargePct')
        rate = f' {pct:g}%' if type(pct) in (int,float) and 0 < pct <= 100 else ''
        lines.append(f"菜单线索 · {menu.get('season') or '季别待核'} · {menu['title']}{rate}。"
                     '仅说明顾客端条款，核对适用门店、车厢或宴会人数及实际分配人。')
        link(menu['title'], menu['url'])
        if rate and 'chargePct' in x and Decimal(str(pct)) != x['chargePct']:
            message = '菜单比例和单周试算比例不同，先确认客群、年份和收费规则。'
            if message not in alerts:
                alerts.append(message)
                lines.append(message)
    def pages(k):
        return '第 '+ '、'.join(map(str,signals[k]))+' 页'
    for estimate in signals.get('tipEstimate',[]):
        lines.append(f"第 {estimate['page']} 页 · 小费参考 {_usd(Decimal(str(estimate['rate'])))}/小时。需确认是个人实得、全池还是含底薪的口径，未叠加到基础收入。")
    if signals.get('dailyPool'):
        lines.append(pages('dailyPool')+' · 按日分配小费，分配比例与每人到手金额待核实。')
    if 'weeklyBox' in signals and ('excluded' in signals or fields.get('tips')):
        msg = '周薪栏标明含小费，不能用它推断基础时薪含小费或把小费再加一遍。'
        if 'excluded' in signals:
            msg = '周薪栏写含小费，正文又有不含小费的描述，先核对范围和真实留存。'
            alerts.append(msg)
        lines.append(msg)
    for key, label in [('tipKeepPct','自愿小费个人留存'),('sharePct','服务费个人分配')]:
        for item in signals.get(key, []):
            lines.append(f"第 {item['page']} 页 · {label} {item['pct']:g}% 的线索，核对分母、角色和结算周期。")
    bundled = fields.get('tips') == 'included' or 'bundled' in signals
    if bundled:
        ref = pages('bundled') if 'bundled' in signals else '工资栏'
        alerts.append(ref+' · 报价可能含浮动收入。区分总周薪、现金时薪和另付部分，禁止重复叠加。')
        lines.append(alerts[-1])
    comparisons = _compare(report, fields, lines, alerts, bundled)
    if comparisons:
        link('SWT 同等工资及福利 · §62.32(i)', SWT)
    service = 'service' in signals or menus or {'chargePct','servicePaid','sharePct','eligibleSales'} & set(x)
    pool = 'pool' in signals or {'grossTips','tipKeepPct'} & set(x)
    if 'pool' in signals and fields.get('tips') is False:
        alerts.append('岗位栏无小费，正文提到分池。先按岗位确认资格，不能预支。')
        lines.append(alerts[-1])
    if pool:
        ref = pages('pool') if 'pool' in signals else '单周演示'
        lines.append(ref+' · 确认按销售额、总小费还是积分分池，哪些岗位参加、个人实留比例和哪天结清。')
    if service:
        for rec in signals.get('chargePct', []):
            lines.append(f"第 {rec['page']} 页服务费比例线索 {rec['pct']:g}%，请核对收费基数和适用客群。")
        alerts.append('服务费归属待核。强制收费按联邦口径与自愿小费分开，不能把顾客付费全算给本人。')
        lines.append(alerts[-1]+'分给员工的部分应核入正常工资率，按用工地点另查州法。')
    if fields.get('tips') or pool or service or 'retainedTips' in x or 'tip' in signals:
        if not pool and not service:
            lines.append('请区分自愿小费、刷卡结算与强制服务费，核实菜单、分池、实际留存和结算日。')
        link('美国劳工部 · 小费池与强制服务费', TIP)
    if 'commission' in signals or 'commission' in x:
        ref = pages('commission') if 'commission' in signals else '单周演示'
        rates = '、'.join(str(a['pct'])+'%' for a in signals.get('commissionPct', []))
        lines.append(ref+' · 提成'+('比例线索 '+rates if rates else '')+'。核实适用销售额、退单与结算周，按适用规则核入正常工资率。')
        link('29 CFR 778.117 · 提成', COMM)
    if 'bonus' in signals or 'bonus' in x or service:
        if 'bonus' in signals or 'bonus' in x:
            ref = pages('bonus') if 'bonus' in signals else '单周演示'
            lines.append(ref+' · 核实奖金条件。符合计薪条件的奖励按归属周分摊后回算加班，真正酌情奖金另核。')
        link('美国劳工部 · 奖金及加班工资', BONUS)
    scenario = _week(x, lines)
    if links:
        lines.append('工资规则核对日 2026-12-29。按工作地、工作周和实际职责向 Sponsor 复核适用范围及例外。')
    return dict(signals=signals, lines=lines, alerts=alerts, links=links, scenario=scenario,
                comparisons=comparisons, summary=alerts[0] if alerts else '')
