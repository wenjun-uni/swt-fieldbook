"""Dated stress cases, kept separate from the participant's budget and confirmed terms."""
from datetime import date, timedelta
from decimal import Decimal as D, ROUND_HALF_UP
from math import isfinite
import brief
import calendar_check
import country_window
import pay_calendar
import review

usd = brief.usd
DAY = timedelta(days=1)


def cents(value):
    return int((D(str(value))*100).quantize(D(1), rounding=ROUND_HALF_UP))


def net(amount, pct):
    return int((amount*(1-D(str(pct))/100)).quantize(D(1), rounding=ROUND_HALF_UP))


def day(value):
    try:
        return date.fromisoformat(value)
    except (ValueError, TypeError):
        return None


def period(f, windows, length):
    """Pick one *illustration* bounded by one pair. Trim residual days explicitly."""
    if len(windows)>1:
        return None, '原件有多组配对日期，需先选定一组，不能拼接不同批次。'
    if windows or f.get('start') or f.get('end'):
        w = windows[0] if windows else f
        a,b = day(w.get('start')),day(w.get('end'))
        if not a or not b or a>b:
            return None,'缺少可配对的起止日期。'
        n,leftover=divmod((b-a).days+1,7)
        if (length and length!=n) or not 1<=n<=26:
            return None,'输入周数与日期不匹配或超出短期项目演示范围。'
        msg='按同一组起止日期的完整周。'
        if leftover:
            msg+=f'末尾 {leftover} 天的工资和开支未计，待取得逐日排班和租约。'
        return (a,n),msg
    lo,hi,first,last=[day(f.get(k)) for k in ('earliestStart','latestStart','earliestEnd','latestEnd')]
    if not all((lo,hi,first,last)) or lo>hi or first>last:
        return None,'未读到一组完整的日期窗口，不假设工作日期。'
    # Both dates must be valid on the same illustration, inclusive of the last day.
    for n in sorted(range(1,27),key=lambda w:(abs(w-(length or 12)),w)):
        if length and n!=length:
            continue
        a=max(lo,first-DAY*(7*n-1))
        if a<=hi and a+DAY*(7*n-1)<=last:
            return (a,n),'在开工和结束窗口内选取一组相容日期做演示，实际日期待确认。'
    return None,'工期和日期窗口无法组成相容的整周示例。'


def levels(f,d,narr,terms,ctx):
    """Do not fill an unknown mean, even for an explicit lower bound."""
    bound=review.limits(terms) if 'hours' not in ctx['fields'] else None
    floor=narr.get('minimumHours') or f.get('guaranteed')
    h=d.get('hours')
    points={}
    def put(x,name):
        if type(x) in (int,float) and 0<x<=168 and x not in points:
            points[x]=name
    put(floor,'下限条款待核')
    put(d.get('low') or d.get('hoursLow'),'低档')
    put(h,'参考排班')
    put(d.get('high') or d.get('hoursHigh'),'高档')
    if bound and h is None:
        put(bound['value'],'边界对照')
        put(bound.get('high'),'区间上端')
        if bound['op'].startswith('>') and f.get('overtimeAvailable') is not False:
            put(bound['value']+5,'增加 5 小时')
    if h and len(points)<3:
        if not floor or h-2>=floor:
            put(h-2,'少 2 小时')
        if h+2<=40 or f.get('overtimeAvailable') is not False:
            put(h+2,'多 2 小时')
    if len(points)==1 and floor and not h:
        put(min(40,floor+4) if floor<40 else floor+4,'增加排班')
    if h and h>=16 and not floor and not d.get('low') and not d.get('hoursLow'):
        put(h-8,'少 8 小时压力测试')
    elif h and h>=32 and len(points)<3 and not floor and f.get('overtimeAvailable') is False:
        put(h-8,'少 8 小时压力测试')
    return sorted(points.items())


def distribute(hours,days):
    """Hundredths of hours. Preserve the exact total across days."""
    per,extra=divmod(cents(hours),days)
    return [(per+(i<extra))/100 if i<days else 0 for i in range(7)]


def custom(ctx):
    """Optional assistant transcribed, repeating 7-day schedule, never inferred."""
    values=ctx.get('shiftHours')
    if values is None:
        return
    if (not isinstance(values,list) or len(values)!=7 or
            any(type(v) not in (float,int) or not isfinite(v) or not 0<=v<=24 or round(v,2)!=v for v in values)
            or not sum(values)):
        raise ValueError('shiftHours 须按一个工作周给出 7 个每日带薪小时数，休息填 0。')
    return values


def analyze(f,d,ctx,report,windows,food):
    n=report['narrative']
    lease=report['lease']
    model=report['payCalendar']
    schedule=custom(ctx)
    result=dict(cases=[],wait=[],notes=[])
    note=result['notes'].append
    window=report.get('countryWindow',{})
    if window.get('block'):
        note('先解决第 5 项的日期限制，未用交集擅自改写原定离岗日。')
        return result
    if window.get('bounds'):
        f=dict(f,**window['bounds'])
    explicit=bool({'start','end'} & ctx['fields'].keys())
    bounds=ctx.get('windows',{})
    if explicit:
        windows=[]
        if not (f.get('start') and f.get('end')):
            note('人工复核日期不完整，暂不选择原件中的其他日期。')
            return result
        note('采用复核后的起止日，原件其他日期仅作对照。')
    if not explicit and windows and f.get('start') and f.get('end'):
        same=[w for w in windows if (w['start'],w['end'])==(f['start'],f['end'])]
        if not same:
            note('不同栏目中的起止日不一致，先确认本人合同。')
            return result
    if bounds:
        try:
            limits=calendar_check.compare(bounds)['日历交集']
        except (ValueError,TypeError):
            limits=None
        if not limits:
            note('没有可用的本人日期交集，暂不做整季试算。')
            return result
        if 'offer' in bounds and not explicit:
            f=dict(f,start=bounds['offer'][0],end=bounds['offer'][1])
            windows=[]
            note('采用复核日历中的岗位起止日，其他批次另核。')
    dates,basis=period(f,windows,d.get('weeks'))
    note(basis)
    if not dates or not d.get('rate') or d.get('tips')=='included':
        if not d.get('rate'):
            note('需要独立的现金时薪，含小费的合价不可再次加小费。')
        return result
    a,count=dates
    if country_window.over_limit(a.isoformat(),(a+DAY*(count*7-1)).isoformat()):
        note('演示日期超过四个月，先确认可用的项目和合同日期。')
        return result
    if bounds and (a<day(limits[0]) or a+DAY*(count*7-1)>day(limits[1])):
        note('演示区间超出本人日期交集，请确认获批起止日和最短租期。')
        return result
    days=int(n.get('days') or 5)
    if not 1<=days<=7:
        days=5
    pct=d['pct'] if d.get('pct') is not None else 10
    training=d.get('trainingWeeks')
    if training is None:
        training=n.get('trainingWeeks') or 0
    if training>count or int(training)!=training:
        note('培训时长与示例工期不符，待确认。')
        return result
    training_rate=f.get('trainingRate') if f.get('trainingRate') is not None or 'trainingRate' in ctx['fields'] else n.get('trainingRate')
    if training_rate is not None and training_rate!=d['rate'] and (not training or training_rate<=0):
        note('有不同培训工资但缺对应周数或有效单价，暂不合并计薪。')
        return result
    shift_hours=d.get('trainingHours')
    variable_training=shift_hours is None and any(t['key']=='trainingRange' for t in report['review']['terms'])
    if variable_training:
        note('培训期每周工时预计较少。下表仅将各档全季平均工时均摊到各周作比较，无法据此预测首薪和逐笔到账。培训收入另列。')
    rows=levels(f,d,n,report['review']['terms'],ctx)
    band=report.get('contractCheck',{}).get('scheduledHours')
    if band and not d.get('hours') and len(rows)<=1 and band['low']<40:
        lo=band['low']
        hi=min(40,band['high'])
        existing={v for v,label in rows}
        for value in (lo,(lo+hi)/2,hi):
            if value not in existing:
                rows.append((value,'排班敏感性'))
        rows.sort()
        note('按排班范围内不同工时比较，不从区间推算平均或保证值。')
    if band and band['high']>40 and f.get('overtimeAvailable') is False:
        rows=[(h,'冲突上界，仅压力测试' if h>40 else name) for h,name in rows]
    if schedule:
        rows.append((sum(map(cents,schedule))/100,'逐日班表'))
    # Even without a weekly estimate, a written rotation can use these validated
    # dates independently. Keep the fixed-week cases empty in that situation.
    result.update(start=a.isoformat(),end=(a+DAY*(count*7-1)).isoformat(),weeks=count,pct=pct,days=days,
                  trainingWeeks=training,shiftHours=schedule)
    if not rows:
        note('缺周工时依据，暂停固定周工时试算。')
        return result
    check=report.get('contractCheck',{})
    must=[i for i in range(7) if (a.weekday()+i)%7 in (4,5,6)] if check.get('friSunPages') else []
    if days<len(must):
        note('每周天数不足以覆盖明示必排日，暂停分段核算。')
        return result
    slots=sorted((must+[i for i in range(7) if i not in must])[:days])
    result['dayOffsets']=slots
    def assign(h):
        values=iter(distribute(h,days))
        return [next(values) if i in slots else 0 for i in range(7)]
    if schedule and any(not schedule[i] for i in must):
        note('本人逐日班表未覆盖原件的周末要求，先向主管核实，未改写输入。')
    stable='依次排在周'+'、'.join('一二三四五六日'[(a.weekday()+i)%7] for i in slots)
    note(f"从 {a} 到 {result['end']}，含首尾共 {count} 个完整周。假设首日为工作周起点，按每周 {days} 天、每天一班尽量均分，{stable}。比较用的边界和加减工时都不代表排班承诺。")
    if schedule:
        note('逐日班表一档按以下 7 天循环 · '+' / '.join(f'{x:g}' for x in schedule)+' 小时。')
    if training:
        note(f'前 {training} 周作为培训，'+(f'按每周 {shift_hours:g} 小时' if shift_hours is not None else '暂按该档相同工时')+
             ('、培训时薪 '+usd(training_rate) if training_rate else '、假设同薪')+'。培训是否带薪、实际时长和资格条件待确认。')
    elif n.get('trainingShifts') or shift_hours is not None:
        note('培训只给班数或小时，未拆分单独培训周，示例按正常排班同薪。')
    note(f'各周按 {pct:g}% 模拟预扣，逐周取美分。基础情景不加小费、奖金、二工或退税。实际税额、豁免、计薪周和发薪日待核。')
    meal=d.get('food') if d.get('food') is not None else food
    gear=d.get('gear')
    if gear is None:
        gear=n.get('gear')
    equipment=(lease.get('equipmentDeposit') or {}).get('amount')
    if equipment and d.get('gear') is None and gear==equipment:
        gear=None
        note('装备金额与装备押金相同，购买费是否另计待核，未重复相加。')
    plan=check.get('deposit',{})
    dep=d.get('deposit')
    skip_deposit=bool(plan.get('excludeBeforeFirst'))
    result['payrollDeposit']=skip_deposit
    # A payment plan is a cash movement. Only the non-returned share is a cost.
    holds=[]
    if skip_deposit and plan.get('startAtFirst') and plan.get('period') in ('paycheck','week'):
        number=plan.get('count')
        if type(number)==int and 1<=number<=52:
            if plan.get('each') is not None:
                holds=[cents(plan['each'])]*number
            elif plan.get('total') and not plan.get('conflict'):
                base,extra=divmod(cents(plan['total']),number)
                holds=[base+(i<extra) for i in range(number)]
                result['splitAssumed']=True
                note('原件未列每期金额，以下暂按均摊演示，分币余数放在首期。')
    result['depositHolds']=[x/100 for x in holds]
    if skip_deposit:
        note('首薪前不计从工资代扣的住房押金。'+('仅模拟写明的扣款序列，差额未计，退还及另收时间待核。' if plan.get('conflict') else '最终按实际扣款及退款结算。'))
    if plan.get('conflict') and plan.get('total'):
        result['disputedTotal']=plan['total']
    parts=lease.get('depositTerms') or {}
    rent=d.get('rent')
    fixed=d.get('seasonRent')
    recurring=rent is not None and not lease.get('suppressWeekly')
    housing=cents(rent)*max(count,d.get('minRentWeeks') or 0) if recurring else cents(fixed) if fixed is not None else None
    costs=report['earnings']
    known=meal is not None and housing is not None and not parts.get('conflict')
    payments=d.get('payPeriod')
    payroll=d.get('rentTiming')=='payroll'
    paid_rent=recurring and not lease.get('cycle') and not lease.get('plans')
    result.update(rent=housing/100 if housing is not None else None,food=meal,gear=gear,deposit=dep,
                  period=payments,payroll=payroll,gearDeposit=equipment)
    fee=max(0,cents(dep)-cents(parts['refundCap'])) if dep and parts.get('refundCap') is not None else 0
    result['nonrefundable']=fee/100
    if known:
        daily_meals=cents(meal)*count
        spent=housing+daily_meals+cents(gear or 0)+fee
        note('已计整段租金 '+usd(housing/100)+'、'+('输入餐费' if d.get('food') is not None else '2025 县级候选模型，假设每周自付 21 餐')+
             f' {usd(meal)}/周 × {count} 周'+('、一次装备 '+usd(gear) if gear is not None else '，装备未计')+
             ('、押金内不退部分 '+usd(fee/100) if fee else '')+'。余款还要覆盖其他押金损失、项目费、机票、通勤、旅行等支出。')
        if dep:
            note('住房押金 '+usd(dep)+' 单列占款。'+('即使退到上限也至少损失 '+usd(dep-parts['refundCap'])+'。' if parts.get('refundCap') is not None else '')+'已计的不退部分不再扣，额外扣损及退款日期待核。')
    else:
        note('租金、押金条款或餐费未核齐，只列税前和模拟预扣后，不合并出具余款。')
    if payroll and paid_rent and housing>cents(rent)*count:
        result['outsidePayroll']=(housing-cents(rent)*count)/100
        note('最低租期超过发薪覆盖周数。除工资代扣外还有 '+usd(result['outsidePayroll'])+'，已计入租金总额，缴付时间待确认。')
    if payments and 1<=payments<=4 and paid_rent and dep is None and not skip_deposit and known:
        result['partialWait']=[dict(weeks=i,food=cents(meal)*i/100) for i in range(payments,payments+3) if i<=count]
        if result['partialWait']:
            note('押金未知，仅餐费一项 · '+ '、'.join(str(w['weeks'])+' 周 '+usd(w['food']) for w in result['partialWait'])+'。另加押金、需先付的房租、交通与装备，不能把缺项当免费。')
    if payments and 1<=payments<=4 and paid_rent and (dep is not None or skip_deposit) and known:
        prep=(0 if skip_deposit else cents(dep))+cents(equipment or 0)+cents(gear or 0)
        for wait in range(payments,min(count+1,payments+3)):
            rent_due=cents(rent)*min(wait,max(count,d.get('minRentWeeks') or 0))
            supplies=prep+cents(meal)*min(wait,count)
            result['wait'].append(dict(weeks=wait,needs=(supplies+(0 if payroll else rent_due))/100,
                                       ifPrepaid=(supplies+rent_due)/100,ifPayroll=supplies/100))
    alt_tip=bool(d.get('tips') is True and not any(t['code'] in ('tip_conflict','tip_mixed','tips_included')
                                                   for t in costs['warnings']))
    for hours,label in rows:
        daily=schedule if label=='逐日班表' else assign(hours)
        workdays=sum(x>0 for x in daily)
        first=assign(shift_hours) if shift_hours is not None else daily
        if max(daily)>24 or (training and max(first)>24):
            note('工时超过所列天数能安排的范围，该档暂缓计算。')
            continue
        weekly=[]
        tip_extra=0
        for i in range(count):
            train=i<training
            current=(a+DAY*(7*i)).isoformat()
            m=dict(model,rate=training_rate) if train and training_rate else model
            shifts=first if train else daily
            w=pay_calendar.week(m,current,shifts)
            if w.get('gross') is None:
                weekly=[]
                break
            gross=cents(w['gross'])
            weekly.append(dict(start=current,hours=w['hours'],base=w['base'],rate=m['rate'],ot=w['otHours'],premium=w['premium'],covered=w['covered'],topUp=w['topUp'],
                               gross=gross/100,after=net(gross,pct)/100))
            if alt_tip and not train and tip_extra is not None:
                if not w['covered'] or (m['state']=='MA' and w['topUp']) or (w['topUp'] and len({day['minimum'] for day in w['days'] if day['hours']})>1):
                    tip_extra=None
                    continue
                plus=pay_calendar.week(m,current,shifts,tips=10*workdays)
                if plus.get('gross') is not None:
                    tip_extra+=cents(plus['gross'])-gross
                else:
                    tip_extra=None
        if not weekly:
            continue
        gross=sum(cents(x['gross']) for x in weekly)
        after=sum(cents(x['after']) for x in weekly)
        remaining=after-spent if known else None
        checks=[]
        if payments and 1<=payments<=4 and paid_rent and not variable_training:
            for offset in range(0,count,payments):
                group=weekly[offset:offset+payments]
                hold=cents(rent)*len(group) if payroll else 0
                tranche=(sum(holds[offset:offset+len(group)]) if plan.get('period')=='week'
                         else sum(holds[len(checks):len(checks)+1]))
                left=sum(cents(w['after']) for w in group)-hold-tranche
                checks.append(dict(first=offset+1,last=offset+len(group),held=hold/100,
                                   depositHeld=tranche/100,amount=left/100))
            if sum(cents(x['amount'])+cents(x['held'])+cents(x['depositHeld']) for x in checks)!=after:
                raise ValueError('分期发薪校验失败。')
        lost=[sum(cents(w['after']) for w in weekly[-i:])/100 for i in [1,2] if count>i]
        entry=dict(hours=hours,label=label,weekly=weekly,gross=gross/100,after=after/100,checks=checks,
                   topUp=sum(cents(w['topUp']) for w in weekly)/100,
                   remaining=remaining/100 if known else None,lateLoss=lost,
                   withoutDepositReturn=(remaining+fee-cents(dep))/100 if known and dep is not None else None)
        if known and checks and holds:
            detained=sum(cents(x['depositHeld']) for x in checks)
            entry['pendingRefund']=(remaining+fee-detained)/100
            if parts.get('refundCap') is not None and dep is not None and detained==cents(dep):
                entry['atRefundCap']=(remaining+fee-detained+cents(parts['refundCap']))/100
        if alt_tip and count>training and tip_extra is not None:
            entry.update(tipIncrease=tip_extra/100,tipTest=(count-training)*workdays*10)
        result['cases'].append(entry)
    if any(not w['covered'] for c in result['cases'] for w in c['weekly']):
        note('部分日期没有适用的工资标准，只按报价和条件性加班假设演算，不能据此认定工资合规或足额。')
    # The optional stress case must not change the cash-only baseline.
    if alt_tip and any('tipTest' not in c for c in result['cases']) and training<count:
        note('小费敏感性缺少完整日期或逐班抵扣条件，暂停合并全季小费。')
    if result['cases'] and known:
        c=result['cases'][0]
        if c['lateLoss'] and dep is not None:
            balance=cents(c['remaining'])-cents(c['lateLoss'][0])+fee-cents(dep)
            result.update(shock=balance/100,shockFood=(balance-2000*count)/100)
        # Re-run the dated engine for each candidate. Nonlinear daily and
        # weekly premiums cannot be priced by a single flat hourly divisor.
        if all(w['covered'] for w in c['weekly']) and not schedule and not (training and (shift_hours is not None or training_rate)):
            def after_at(h):
                daily=assign(h/100)
                return sum(net(cents(pay_calendar.week(model,(a+DAY*(7*i)).isoformat(),daily)['gross']),pct)
                           for i in range(count))
            upper=min(4000,days*800)
            at_cap=after_at(upper)
            delta=at_cap-after_at(upper-100)
            supplied=('upfront','arrival','departure','travel','transport','other')
            present=[k for k in supplied if d.get(k) is not None]
            extra=(sum(cents(d[k])*(count if k in ('transport','other') else 1) for k in present)
                   if present else 300000)
            result.update(extra=extra/100,extraFromInput=bool(present),step=delta/100,limit=upper/100,
                          missingExtra=[brief.label(k) for k in supplied if k not in present])
            goal=spent+extra
            if at_cap>=goal:
                low=0
                while low<upper:
                    mid=(upper+low)//2
                    if after_at(mid)>=goal:
                        upper=mid
                    else:
                        low=mid+1
                result['threshold']=low/100
                result['margin']=(after_at(low)-goal)/100
    if n.get('mealPerShift') and meal is not None and d.get('food') is None:
        result['mealSaving']=cents(D(str(meal))*days*count/21)/100
    if n.get('housingBonus') and housing and recurring:
        result.update(bonus=housing/100,bonusAfter=net(housing,pct)/100)
        for c in result['cases']:
            if all(w['hours']==c['hours'] for w in c['weekly']) and c['hours']>40:
                result['extraPremium']=cents(D(housing)/100*(D(str(c['hours']))-40)/D(str(c['hours']))/2)/100
                result['extraHours']=c['hours']
                break
    return result


def integrate(report,x):
    """Keep the paper, chat and dashboard figures on the same cent ledger."""
    report['seasonPath']=x
    s=[None]+report['sections']
    if not x['cases']:
        s[9]['lines'].append('分段试算暂停。' + ''.join(x['notes']))
        return
    first=x['cases'][0]
    primary=next((c for c in x['cases'] if c['label']=='参考排班'),x['cases'][len(x['cases'])//2])
    s[9]['lines'].insert(0,'分段试算按工作日期计算。下方标明“基础时薪”“报价”或“边界”的独立对照不含分期变化，金额不能相加。')
    if x['weeks']!=12:
        s[13]['lines'][:]=[text.replace('按第 9 项的 12 周示意','仅按固定报价的 12 周对照') for text in s[13]['lines']]
    if x['wait']:
        s[9]['lines'][:]=[v for v in s[9]['lines'] if '仅列这些项目，不代表首薪日或最低备款' not in v]
    s[9]['lines'].extend(x['notes'])
    if 'step' in x:
        example='已输入的其他费用合计' if x['extraFromInput'] else '假设其他费用共'
        if x['extraFromInput'] and x['missingExtra']:
            example='未计'+'、'.join(x['missingExtra'])+'，当前只测算已知成本下限。'+example
        threshold=(f"按每周相同工时，至少 {x['threshold']:g} 小时可覆盖，逐周取整后余 {usd(x['margin'])}。"
                   if 'threshold' in x else '在该工时上限内仍无法覆盖。')
        s[10]['lines'].insert(0,f"分段测算 · 每周从 {x['limit']-1:g} 增到 {x['limit']:g} 小时，整段预扣后增加 {usd(x['step'])}。"+
            example+' '+usd(x['extra'])+'，连同第 9 项已计费用，'+threshold+'仅为临界点示例，未计额外押金损失和储蓄目标。')
    if 'shock' in x:
        s[13]['lines'].insert(0,f"叠加压力 · 按 {first['hours']:g} 小时档，最后一周无薪、房租等照付、住房押金全损，余款 {usd(x['shock'])}。每周餐费若再多 $20，余款只剩 {usd(x['shockFood'])}，尚未付其他费用。")
    if x['deposit'] is not None and x['rent'] is not None:
        s[6]['lines'].append('按第 9 项演示，租金和住房押金合计 '+usd(x['rent']+x['deposit'])+'。这是累计金额，首笔付款另核。')

    if first['remaining'] is not None:
        s[1]['lines'].insert(1,f"先用 {x['weeks']} 周、每周 {first['hours']:g} 小时作压力测试。模拟预扣并扣除第 9 项列明的费用后还剩 {usd(first['remaining'])}。若其他支出超过它，这一档会出现缺口。")
    for c in x['cases']:
        text=f"{c['label']} · {c['hours']:g} 小时/周，税前 {usd(c['gross'])}，模拟预扣后 {usd(c['after'])}"
        if c['remaining'] is not None:
            text+='，可覆盖其他费用 '+usd(c['remaining'])
        w=c['weekly']
        if w[0]['gross']!=w[-1]['gross']:
            text+=f"。首周与末周税前分别为 {usd(w[0]['gross'])} 和 {usd(w[-1]['gross'])}"
        s[9]['lines'].append(text+'。')
        if c['lateLoss']:
            s[13]['lines'].append(f"每周 {c['hours']:g} 小时，费用不变，"+'，'.join(
                f"最后 {i} 周无薪则减少 {usd(amt)}"+("，剩 "+usd(c['remaining']-amt) if c['remaining'] is not None else "") for i,amt in enumerate(c['lateLoss'],1))+'。')
    if primary['checks']:
        mode='已扣同期房租' if x['payroll'] else '未扣房租'
        checks=primary['checks']
        if x.get('depositHolds'):
            mode+='，'+('暂按均摊' if x.get('splitAssumed') else '按文件分期')+'扣押金'
            if sum(cents(v) for v in x['depositHolds'])>sum(cents(t['depositHeld']) for t in checks):
                mode+='，示例期未覆盖全部扣款'
            if primary.get('pendingRefund') is not None:
                msg='按示例食宿等开支及已扣押金，退款前可用 '+usd(primary['pendingRefund'])+'。'
                if 'atRefundCap' in primary:
                    msg+='若退到约定上限，可用 '+usd(primary['atRefundCap'])+'。'
                if x.get('disputedTotal'):
                    msg+='若标称押金全部收取且未退，余 '+usd(primary['remaining']-x['disputedTotal'])+'，不能再减一次分期款。'
                s[9]['lines'].append(msg)
        elif x.get('payrollDeposit'):
            mode+='，每期押金待核未扣'
        summary=(usd(checks[0]['amount'])+' × '+str(len(checks))+' 笔'
                 if len({c['amount'] for c in checks})==1 else '、'.join(usd(t['amount']) for t in checks))
        s[9]['lines'].append(f"按每周 {primary['hours']:g} 小时、每 {x['period']} 周结薪一次（尾段单列）模拟每笔到账，{mode}。"+
            summary+'。未定具体到账日期，负值代表另需补款。')
    if x['wait']:
        items='、'.join(f"{w['weeks']} 周 {usd(w['needs'])}" for w in x['wait'])
        timing='住房押金随薪扣，已列装备及其押金和餐费先付，' if x.get('payrollDeposit') else '住房和装备押金、已列装备、餐费先付，'
        if x.get('payrollDeposit') and not x['payroll']:
            s[9]['lines'].append('若房租也从工资扣，以上班后等薪为例，先垫 '+ '、'.join(f"{w['weeks']} 周 {usd(w['ifPayroll'])}" for w in x['wait'])+'。抵达交通和提早入住另计。')
        s[9]['lines'].append('首薪前压力测试 · '+timing+
            ('在岗周租金随工资扣除' if x['payroll'] else '假设逐周预付租金，实际账期待核')+'。'+items+'。只列这些开支，延迟时间为假设。')
        if report['narrative'].get('arrivalHotel'):
            hotel=report['narrative']['arrivalHotel']
            s[7]['lines'].append('若错过接送并按材料价格另住一晚，首档备费由 '+usd(x['wait'][0]['needs'])+' 增至 '+usd(x['wait'][0]['needs']+hotel)+'。不含税费与转乘。')
    if 'mealSaving' in x:
        s[8]['lines'].append(f"若每周 {x['days']} 班、每班一顿免费且确实替代自付餐，参考模型每周变为 {usd(x['food']-x['mealSaving']/x['weeks'])}，{x['weeks']} 周少支出 {usd(x['mealSaving'])}。餐数、收费和培训期是否覆盖待确认，未从基础情景扣减。")
    if 'tipTest' in primary:
        s[10]['lines'].append(f"小费敏感性 · 以 {primary['hours']:g} 小时一档，非培训周每个工作日假设一班，个人每班多留 $10，合计 {usd(primary['tipTest'])}。按已覆盖的补差口径重算，税前合计变化 {usd(primary['tipIncrease'])}，沿用同一预扣比例约增加 {usd(net(cents(primary['tipIncrease']),x['pct'])/100)}。若当地抵扣或分池规则未知，结果仅作假设，$10 不是招聘报价。")
    if x.get('bonus'):
        s[6]['lines'].append('房租照付，返还为零也能看清风险。若全部示例租金 '+usd(x['bonus'])+' 符合返还条件并作为奖金发放，按相同比例预扣后另增 '+usd(x['bonusAfter'])+'。押金另列，不当成奖金或收入。')
        text='绩效返款是否影响加班计薪基数取决于实际约定，不能仅凭“不保证”判断。请向薪资部门核实奖金归属周和补发方式。'
        if 'extraPremium' in x:
            text+=f"仅假设奖金全额计入、按相同工时均摊且适用联邦周加班，每周 {x['extraHours']:g} 小时的半倍差额合计约 {usd(x['extraPremium'])}，未计入预算。"
        s[13]['lines'].append(text)
        brief.link(s[13],'美国劳工部 · 奖金与计薪基数','https://www.dol.gov/agencies/whd/fact-sheets/56c-bonuses')
        brief.link(s[13],'29 CFR 778.209 · 奖金归属','https://www.law.cornell.edu/cfr/text/29/778.209')
    for c in x['cases']:
        if len(c['weekly'])!=x['weeks'] or any(sum(cents(w[k]) for w in c['weekly'])!=cents(c[k]) for k in ['gross','after']):
            raise ValueError('周薪与全季工资未对平。')
        if c['remaining'] is not None and cents(c['after'])-cents(x['rent'])-cents(x['food'])*x['weeks']-cents(x['gear'] or 0)-cents(x.get('nonrefundable',0))!=cents(c['remaining']):
            raise ValueError('余款与分项开支未对平。')
