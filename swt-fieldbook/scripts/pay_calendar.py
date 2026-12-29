"""Illustrative dated pay for seven consecutive days of one workweek, in USD.

A point-in-time wage snapshot is never extrapolated to other work dates. Only
separate cash offers enter this model. Tips are retained voluntary tips, never
service fees. Weekly pay rounds once per component (nearest cent, halves up).
"""
from datetime import date, timedelta
from decimal import Decimal as D, ROUND_HALF_UP
from urllib.parse import urlsplit
import re

import brief
import wage_reference

DOL='https://www.dol.gov/agencies/whd/fact-sheets/'
AK='https://labor.alaska.gov/lss/forms/'
KEYS={'state','start','end','minimum','cashMinimum','noCredit','daily','url','scope','checked'}
ZERO=D('0')
CENT=D('0.01')


def _num(v,limit,minimum=0):
    if type(v) not in (int,float) or not minimum<=v<=limit:
        raise ValueError('时薪、工时或小费不在可演算范围内。')
    return D(str(v))


def _date(v):
    if not isinstance(v,str) or not re.fullmatch(r'20[0-9]{2}-[0-9]{2}-[0-9]{2}',v):
        raise ValueError('工资适用期和工作日须为 YYYY-MM-DD。')
    return date.fromisoformat(v)


def _source(v):
    if not isinstance(v,str) or len(v)>520 or re.search(r'[\s<>"@\\]|[?&](?:token|signature|key|email|name)=',v,re.I):
        raise ValueError('请提供公开、无个人标识的工资来源。')
    u=urlsplit(v)
    if u.scheme!='https' or not u.hostname or '.' not in u.hostname or u.password or u.username:
        raise ValueError('工资来源必须为公开 HTTPS 链接。')


def _validate(state,rows):
    if not isinstance(rows,list) or not 1<=len(rows)<=24:
        raise ValueError('payCalendar 须为 1 至 24 段带生效范围的参考。')
    if not re.fullmatch('[A-Z]{2}',state or ''):
        raise ValueError('请先确认 Offer 的实际工作州。')
    periods=[]
    for p in rows:
        if not isinstance(p,dict) or set(p)-{'otUrl'}!=KEYS or p['state']!=state:
            raise ValueError('请核对 payCalendar 字段和实际工作州。')
        start,end,checked=(_date(p[k]) for k in ('start','end','checked'))
        if end<start or checked>date.today():
            raise ValueError('工资起止日倒置或核查日在未来。')
        a,b=(_num(p[k],1000,.01) for k in ('minimum','cashMinimum'))
        if any(x!=x.quantize(CENT) for x in (a,b)) or a<b or type(p['noCredit'])!=bool or p['noCredit']!=(a==b):
            raise ValueError('复核工资的现金下限、抵扣口径或精度有误。')
        if state in ('CA','AK','MN','WA','NV') and not p['noCredit']:
            raise ValueError('与内置不可抵扣规则相冲突，请先核实官方依据。')
        daily=p['daily']
        if daily is not None and (type(daily)!=int or not 1<=daily<=24):
            raise ValueError('daily 须为整数小时或 null。')
        if state in ('AK','CA') and daily!=8:
            raise ValueError('AK / CA 暂只支持一般成人日超 8 小时示例。')
        if daily and state not in ('AK','CA') and not p.get('otUrl'):
            raise ValueError('另设日加班门槛须附 otUrl 依据。')
        _source(p['url'])
        if 'otUrl' in p:
            _source(p['otUrl'])
        scope=p['scope']
        if (not isinstance(scope,str) or not scope.strip() or len(scope)>460 or
                re.search(r'@|https?://|(?:\+?\d[ .()\-]*){9,}|\b(?:passport|sevis|ssn|social security|e-?mail|name of employee)\b',scope,re.I)):
            raise ValueError('工资适用范围须为脱敏的简短事实。')
        periods.append(dict(p))
    periods.sort(key=lambda x:x['start'])
    if any(a['end']>=b['start'] for a,b in zip(periods,periods[1:])):
        raise ValueError('同一工作日不能套用多套工资参考。请按当地适用标准切分有效期。')
    return periods


def model(fields,ctx):
    """Validated host periods replace the bundled schedule, including its gaps."""
    state=fields.get('state')
    reviewed='payCalendar' in ctx
    periods=_validate(state,ctx['payCalendar']) if reviewed else wage_reference.periods(state)
    rate=fields.get('rate') if fields.get('tips')!='included' else None
    return dict(state=state,rate=rate,tipped=fields.get('tips') is True,
                periods=periods,reviewed=reviewed,year=fields.get('year'),
                start=fields.get('start') or fields.get('earliestStart'),
                end=fields.get('end') or fields.get('latestEnd'),
                listed=fields.get('overtimeRate'),snapshot=bool(ctx.get('wageCheck')))


def _overlap(model):
    year=model.get('year')
    lo=model.get('start') or (f'{year}-01-01' if year else None)
    hi=model.get('end') or (f'{year}-12-31' if year else None)
    refs=[p for p in model['periods'] if (not lo or p['end']>=lo) and (not hi or p['start']<=hi)]
    if lo and hi and lo>hi:
        refs=[]
    return lo,hi,refs


def single_reference(model):
    """First applicable *reviewed* interval, only for labeled single-week examples."""
    if not model.get('reviewed'):
        return None
    lo,hi,refs=_overlap(model)
    if not refs:
        return None
    p=refs[0]
    ref={key:p[key] for key in ('state','minimum','cashMinimum','noCredit','url','checked')}
    prefix='日期待核。' if not lo or not hi else ''
    scope=prefix+f"单周只取首段 {p['start']} 至 {p['end']} 的参考。其他日期见分段试算。"+p['scope']
    return dict(ref,asOf=p['start'],scope=scope[:460])


def _money(x):
    return x.quantize(CENT,rounding=ROUND_HALF_UP)


def week(model,start_iso,daily_hours,tips=0):
    """One employer, one job, no bonuses. 'base' is quoted pay before premiums.

    Daily OT first, then only remaining straight hours count toward 40.
    A blended regular rate for weeks spanning rate changes is an assumption.
    'covered' denotes date coverage only, never legal eligibility.
    """
    start=_date(start_iso)
    if not isinstance(daily_hours,(list,tuple)) or len(daily_hours)!=7:
        raise ValueError('每个工作周需按顺序提供七天工时，休息日填 0。')
    hours=[_num(x,24) for x in daily_hours]
    total=sum(hours)
    tips=_money(_num(tips,1000000))
    if tips and not total:
        raise ValueError('零工时周无法分配本周小费。')
    cash=model.get('rate')
    state=model.get('state')
    if not cash:
        return dict(hours=float(total),gross=None,cash=None,base=None,premium=None,
                    topUp=None,tips=float(tips),otHours=None,dailyOT=None,weeklyOT=None,
                    doubleOT=None,covered=False,notes=['未确认独立现金时薪。'],days=[])
    cash=_num(cash,1000000,.001)
    notes=[]
    days=[]
    covered=True
    regular=straight=daily_ot=double_ot=weekly_ot=credit=ZERO
    for i,h in enumerate(hours):
        dt=(start+timedelta(days=i)).isoformat()
        p=next((p for p in model['periods'] if p['start']<=dt<=p['end']),None)
        if h and not p:
            covered=False
        floor=D(str(p['minimum'])) if p else ZERO
        ref=max(cash,floor)
        regular+=ref*h
        # The tip offset never discounts the OT premium or fills a shortfall
        # below the employer's minimum direct cash rate.
        if p and not p['noCredit'] and model['tipped'] and cash>=D(str(p['cashMinimum'])):
            credit+=(ref-cash)*h
        threshold=p.get('daily') if p else None
        d=max(ZERO,h-threshold) if threshold else ZERO
        twice=ZERO
        if p and state=='CA':
            seventh=i==6 and all(hours)
            twice=max(ZERO,h-(8 if seventh else 12))
            if seventh:
                d=h
        before=max(ZERO,straight-40)
        straight+=h-d
        extra=max(ZERO,straight-40)-before
        daily_ot+=d
        double_ot+=twice
        weekly_ot+=extra
        days.append(dict(date=dt,hours=float(h),rate=float(ref),
                         minimum=p['minimum'] if p else None,covered=bool(p),
                         dailyOT=float(d),weeklyOT=float(extra),doubleOT=float(twice)))
    ot=daily_ot+weekly_ot
    basis=regular/total if total else cash
    premium=_money((ot+double_ot)*basis/2)
    base=_money(total*cash)
    if not covered:
        notes.append('工资适用期未覆盖所有出勤日。缺口只按现金报价和假设周超 40 演算，须补核当地标准。')
    if len({x['rate'] for x in days if x['hours']})>1 and ot:
        notes.append('跨调薪周按全周工时加权计算加班基数，需核对实际算法。')
    if tips and credit and state=='MA':
        raise ValueError('MA 需逐班核对小费，不能只给一周合计。可先用零小费参考。')
    if tips and credit and (not covered or len({x['minimum'] for x in days if x['hours']})>1):
        raise ValueError('小费抵扣跨费率或未覆盖期，须按有效班次拆分。可先用零小费参考。')
    if tips and credit:
        notes.append('仅按允许且已满足全周小费抵扣条件试算，须核实逐班要求和告知记录。')
    if tips and not model['tipped']:
        raise ValueError('请先核对本岗位能否留存小费。')
    top=max(ZERO,_money(regular)-base-min(tips,_money(credit)))
    employer=base+top+premium
    return dict(hours=float(total),base=float(base),gross=float(employer+tips),
                cash=float(employer),premium=float(premium),topUp=float(top),
                tips=float(tips),otHours=float(ot),dailyOT=float(daily_ot),
                weeklyOT=float(weekly_ot),doubleOT=float(double_ot),
                covered=covered,notes=notes,days=days)


def integrate(report,model):
    """Expose period coverage, sources and an illustrative daily OT counterexample."""
    report['payCalendar']=model
    plan,earn,risk=(report['sections'][i] for i in (0,8,12))
    state=model['state']
    lo,hi,refs=_overlap(model)
    if not state or not model.get('rate'):
        earn['lines'].append('工作州或独立现金时薪待核，暂停按日期套用最低工资。')
        return
    if model['snapshot'] and not model['reviewed']:
        earn['lines'].append('单日复核只用于单周对照。分段试算仅使用带起止日的工资依据，二者冲突时请核实适用日期与辖区。')
    if not refs:
        earn['lines'].append('本时段缺少可逐日引用的工资标准。报价试算未补当地工资差额，单日快照不外推到全季。')
    else:
        if not lo or not hi:
            earn['lines'].append('在岗日期待定，以下适用期供对照。')
        elif (refs[0]['start']>lo or refs[-1]['end']<hi or
              any((_date(b['start'])-_date(a['end'])).days>1 for a,b in zip(refs,refs[1:]))):
            earn['lines'].append('工资参考未覆盖整个日期窗口。缺口仍按报价演示，不沿用相邻期间的标准。')
        earn['lines'].append('分段演算先假设适用所列标准，小费按零。非零小费另算。核实当地、行业、雇主规模、年龄与培训例外。报价和个人预算保留原值。')
    usd=brief.usd
    source='对话复核' if model['reviewed'] else '内置资料'
    cash=D(str(model['rate']))
    for p in refs:
        rule='小费不可抵扣' if p['noCredit'] else '仅合资格小费岗位现金下限 '+usd(p['cashMinimum'])
        rate=D(str(p['minimum']))
        line=f"{state} · {p['start']} 至 {p['end']} · {p['scope']}，每小时 {usd(rate)}，{rule}。"
        if rate>cash:
            gap=rate-cash
            line+=f'若零小费并适用该标准，较现金报价每小时需补 {usd(gap)}。'
            if p['noCredit'] or not model['tipped'] or cash<D(str(p['cashMinimum'])):
                msg=f"报价 {usd(cash)} 低于 {p['start']} 起的参考标准。核实适用条件，要求书面确认调薪及加班基数。"
                plan['lines'].insert(1,msg)
                report.get('review',{}).get('checks',[]).append(msg)
        if p['daily']:
            line+=f"按日超 {p['daily']} 小时试算。"
        listed=model.get('listed')
        regular=max(rate,cash)
        if listed and (p['noCredit'] or cash>=rate or not model['tipped']):
            overtime=_money(regular*D('1.5'))
            if overtime!=D(str(listed)):
                line+=f'整周同一费率时，1.5 倍为 {usd(overtime)}，表列 {usd(listed)}，请确认对应时段。'
        if listed and len(refs)>1 and (p['daily'] or 8)>=8 and (p['noCredit'] or cash>=rate or not model['tipped']):
            line+=f'若一周六天均排 7.5 小时，合计 45 小时，按周超 40 演示税前 {usd(_money(regular*D("47.5")))}。'
        earn['lines'].append(line)
        brief.link(earn,f"{state} 工资适用期 · {source} {p['checked']}",p['url'])
        if p.get('otUrl'):
            brief.link(risk,f"{state} 日加班 · {source} {p['checked']}",p['otUrl'])
    risk['lines'].append('假设未豁免，按同一雇主固定工作周核算。先计已知日加班，再计普通工时中周超 40 的部分，不重复。跨费率周以工时加权估算，其他日门槛、特殊工制和法定例外待核。')
    brief.link(risk,'联邦加班与多费率 · 2026-12-29',DOL+'23-flsa-overtime-pay/')
    if model['tipped']:
        brief.link(risk,'小费须实际收到，另核抵扣条件 · 2026-12-29',DOL+'15-tipped-employees-flsa')
    risk['lines'].append('若完工奖或住宿返款属于计薪报酬，可能需要回算加班差额。试算未纳入，须确认奖金条件和覆盖周。')
    brief.link(risk,'奖金与正常工资率 · 2026-12-29',DOL+'56c-bonuses')
    if state=='AK':
        risk['lines'].append('阿拉斯加州加班规则对日常经营雇员不足 4 人的雇主等有例外。另查联邦适用性及多费率算法。')
        brief.link(risk,'AK 加班例外 · AS 23.10.060(d)',AK+'Pam100.pdf#page=21')
        brief.link(risk,'AK 日加班及加权方式 · 州劳动部门',AK+'Restaurant-Industry.pdf?q=020526#page=2')
    elif state=='CA':
        risk['lines'].append('加州一般成人示例中，日超 12 小时部分按双倍。同一工作周连上第 7 天时，前 8 小时按 1.5 倍，后段双倍。确认行业标准及特殊工制。')
        brief.link(risk,'CA 加班与连上七天','https://www.dir.ca.gov/dlse/FAQ_Overtime.htm')
        brief.link(earn,'CA 小费与最低工资','https://www.dir.ca.gov/dlse/faq_tipsandgratuities.htm')
    elif state=='MN':
        brief.link(earn,'MN 小费与最低工资','https://dli.mn.gov/tips')
    elif state=='MA':
        risk['lines'].append('马萨诸塞州须逐班补差，不能只给全周小费合计。')
        brief.link(risk,'MA 逐班核对','https://www.mass.gov/guides/pay-and-recordkeeping')
    if refs and refs[-1]['daily']==8:
        last=refs[-1]
        example=max(cash,D(str(last['minimum'])))
        total=_money(example*D('40.5'))
        risk['lines'].append(f"排班敏感性 · 若全周按 {usd(example)}/小时、无小费，9 + 7 + 6 + 6 + 6 + 6 + 0 共 40 小时，日超时 1 小时，税前 {usd(total)}，较均分五天多 {usd(_money(example/2))}。")
