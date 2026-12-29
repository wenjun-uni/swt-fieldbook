"""Page-backed review and explicitly separate what-if calculations for a single offer."""
from decimal import Decimal as D, ROUND_HALF_UP

import brief
import stress


def amount(*factors):
    x=D(1)
    for value in factors:
        x*=D(str(value))
    return float(x.quantize(D('.01'),rounding=ROUND_HALF_UP))


def limits(terms):
    """Keep the original inequality. Disagreeing terms are never averaged."""
    hours=[t for t in terms if t['key']=='hours' and t['basis'] in ('average','estimated')]
    distinct={(t['op'],t['value'],t.get('high')) for t in hours}
    if len(distinct)!=1:
        return None
    t=hours[0]
    if t['op'] not in ('>','<','>=','<=','range'):
        return None
    return t


def basis_text(t):
    return (f"{t['value']:g}–{t['high']:g}" if t['op']=='range' else f"{t['op']}{t['value']:g}")+' h'


def illustrate(d,terms,windows,ctx):
    """No implicit weeks, personal net, commuting cost or tax rate."""
    bound=limits(terms) if d.get('hours') is None and 'hours' not in ctx['fields'] else None
    ret=dict(hoursText=basis_text(bound) if bound else '',examples=[],seasons=[])
    if not d.get('rate') or d.get('tips')=='included':
        return ret
    if bound:
        hh=[bound['value']]
        if 'high' in bound:
            hh.append(bound['high'])
    elif d.get('hours') is not None:
        hh=[d['hours']]
    else:
        return ret
    rent=d.get('rent')
    for h in hh:
        if not 0<=h<=168:
            continue
        gross=amount(stress.week_pay(d['rate'],h,d.get('applyWeeklyOT')))
        row=dict(hours=h,gross=gross,afterRent=round(gross-rent,2) if rent is not None else None)
        ret['examples'].append(row)
    if len(ret['examples'])!=1 or d.get('trainingWeeks') or ctx.get('windows'):
        return ret
    # Only complete seven-day multiples. Do not silently choose one of several dates.
    bonuses={t['value'] for t in terms if t['key']=='bonus' and t['op'] in ('=','<=') and t['unit']=='USD/hour'}
    for win in windows:
        weeks,rest=divmod(win['days'],7)
        if not 1<=weeks<=17 or rest or (d.get('weeks') and weeks!=d['weeks']):
            continue
        gross=amount(stress.week_pay(d['rate'],hh[0],d.get('applyWeeklyOT')),weeks)
        housing=amount(rent,max(weeks,d.get('minRentWeeks') or 0)) if rent is not None else None
        ret['seasons'].append(dict(start=win['start'],end=win['end'],page=win['page'],weeks=weeks,
            gross=gross,housing=housing,afterRent=round(gross-housing,2) if housing is not None else None,
            possibleBonus=amount(hh[0],weeks,next(iter(bonuses))) if len(bonuses)==1 else None))
    return ret


def integrate(raw,ctx,report,role,travel,d,hist):
    f,terms=raw['fields'],raw.get('terms',[])
    s=[None]+report['sections']
    usd=brief.usd
    blocked=raw.get('lease',{}).get('suppressWeekly')
    review=illustrate(d,terms,[] if blocked else travel['windows'],ctx)
    review.update(role=role['name'],basis=role.get('basis','unknown'),activities=role.get('activities',[]),
        windows=travel['windows'],terms=terms,checks=[],origins={})
    for k in d:
        review['origins'][k]=('本人输入' if k in ctx['budget'] else '演算假设' if k in ctx['assumptions'] else
            '复核' if k in ctx['fields'] else '自动识别')
    for t in terms:
        changed=t['key'] in ctx['fields']
        line=f"第 {t['page']} 页 · "+('初读，已另行复核 · ' if changed else '')+t['message']
        if blocked and t['key']=='rent' and t['unit']=='USD/week' and raw['lease'].get('plans'):
            s[6]['lines'].append(brief.pages([t['page']])+' · 周费栏 '+brief.usd(t['value'])+'，按第 6 项核对均摊、实际分期与个人应付额。')
            continue
        if t['section']==2 and t['op']=='=' and f.get(t['key'])==t['value'] and not changed:
            continue
        if t['key']=='rent' and t['basis']=='unknown' and any(x['key']=='rent' and x['basis']=='person'
                and all(x[k]==t[k] for k in ('value','page','unit')) and (x['op']==t['op'] or x['op']=='~' and t['op']=='=') for x in terms):
            continue
        if t['key']=='distance' and travel['lines'].get(7) and any('距离' in line for line in travel['lines'][7]):
            continue
        s[t['section']]['lines'].append(line)
    for n,lines in travel['lines'].items():
        s[n]['lines'].extend(lines)
    bound=review['hoursText']
    examples=review['examples']
    if bound:
        s[1]['lines'].insert(1,'文件周工时 '+bound+'，没有可直接使用的单一均值。请核对新人最少实际带薪工时。')
        if examples:
            rows=[]
            for e in examples:
                text=f"若按 {e['hours']:g} 小时，周税前 "+usd(e['gross'])
                if e['afterRent'] is not None:
                    text+='，扣列示周租后 '+usd(e['afterRent'])
                rows.append(text)
            line='边界试算 · '+'。'.join(rows)+'。严格大于或小于时，边界本身不在范围内。结果不代表保底或实发。'
            s[1]['lines'].insert(2,line)
            s[9]['lines'].insert(0,line)
            s[13]['lines'].append('每周少排 4 小时，按基础时薪每周少 '+usd(amount(4,d['rate']))+'，连续 4 周少 '+usd(amount(16,d['rate']))+'。只作变动示例。')
        s[14]['rows'][0]=['人事与薪资',f'文件写每周 {bound}。新人淡周实际带薪几小时？书面最低工时、首薪日及各项扣款是什么？',
            f'The listing says {bound} per week. What are paid hours for a new hire in a slow week, the written minimum, first payday and deductions?']
    if review['seasons']:
        s[9]['lines'].append('整周日期演示 · 仅展示恰好整周的组合。假设每周均按上述'+('边界' if bound else '参考工时')+'计薪及逐周计租，未单列培训、税费和其他开销，不代表获批日期或有薪周数。')
        for w in review['seasons']:
            text=f"第 {w['page']} 页 · {w['start']} 至 {w['end']} · {w['weeks']} 周税前 "+usd(w['gross'])
            if w['housing'] is not None:
                text+='，房租 '+usd(w['housing'])+'，剩 '+usd(w['afterRent'])
                if f.get('uniform') and d.get('gear') is None:
                    text+='，如另付一次制服费后剩 '+usd(w['afterRent']-f['uniform'])
            if w['possibleBonus'] is not None:
                text+='。若所有小时都符合奖金条件，按所列金额另算 '+usd(w['possibleBonus'])+'，未计入前述金额'
            s[9]['lines'].append(text+'。')
    if f.get('uniform'):
        s[9]['lines'].append('制服费 '+usd(f['uniform'])+'。核实是否计入装备费、何时扣和能否退还，个人预算内同一笔只填一次。')
    if d.get('deposit'):
        msg='押金 '+usd(d['deposit'])+' 可能占用现金，先核对退款条件和到账日。'
        if d.get('rent') and d.get('rentTiming')!='payroll' and not raw.get('depositTerms') and not d.get('payPeriod'):
            msg+='若押金与两周房租都要先交，仅这两项需 '+usd(d['deposit']+2*d['rent'])+'，还需另备生活费。'
        s[9]['lines'].append(msg)
    if travel['question']:
        s[14]['rows'][2]=['住宿与排班负责人',*travel['question']]
    overtime=any(x['code']=='conflict_overtimeAvailable' for x in raw['issues'])
    if overtime and not bound and not any(x['code']=='weekly_mismatch' for x in raw['issues']):
        s[14]['rows'][0]=['人事与薪资','加班说明前后不一。新人淡周实际有多少带薪工时？加班怎样批准和结算？',
            'The overtime descriptions differ. How many paid hours do new hires get in a slow week and how is overtime approved and paid?']
    if f.get('overtimeRate') is not None:
        s[9]['lines'].append('表列加班时薪 '+usd(f['overtimeRate'])+('。周超 40 小时部分按 1.5 倍计薪。费率不代表保证排班。' if d.get('applyWeeklyOT') else '。费率不能证明有加班机会，基础时薪对照不含加班溢价。'))
    if f.get('seasonAverageMinimum'):
        avg=f['seasonAverageMinimum']
        line=brief.pages(raw['evidence'].get('seasonAverageMinimum'))+f' · 材料写整个项目平均每周至少 {avg:g} 小时。单周可以低于该值，核实统计周期及淡周补班。'
        s[1]['lines'].append(line)
        s[9]['lines'].append(line)
    if ctx.get('questions'):
        s[14]['rows']=[list(q) for q in ctx['questions']]
    checks=review['checks']
    for issue in raw['issues']:
        if issue['code']=='missing_fields' or issue['code'].startswith('review_'):
            continue
        line=(brief.pages(issue['pages'])+' · ' if issue['pages'] else '')+issue['message']
        if line not in checks:
            checks.append(line)
    if bound:
        checks.insert(0,'工时 '+bound+' 只做边界对照，核对淡周实发和书面下限。')
    if f.get('minimumAge'):
        msg=brief.pages(raw['evidence'].get('minimumAge'))+f" · 岗位要求至少 {f['minimumAge']} 岁。先确认达龄截止日，未满足前暂缓接受。"
        s[1]['lines'].insert(int(raw['status']!='ok'),msg)
        checks.insert(0,msg)
    schedules={t['value'] for t in terms if t['key']=='schedule'}
    if len(schedules)==1 and d.get('rate') and d.get('tips')!='included':
        h=next(iter(schedules))
        if h!=d.get('hours'):
            week=amount(stress.week_pay(d['rate'],h,d.get('applyWeeklyOT')))
            txt=f'若班表所列 {h:g} 小时都计薪，周税前 '+usd(week)+('。周超 40 小时部分已按 1.5 倍计入。' if d.get('applyWeeklyOT') else '。未含小费或加班溢价，不覆盖原工时栏。')
            s[9]['lines'].insert(0,txt)
            s[1]['lines'].append(txt)
            review['scheduleExample']=dict(hours=h,gross=week)
    if not blocked and bound and examples and not s[9]['rows']:
        # With an unknown mean, contrast dollar exposure without inventing a central value.
        s[9]['lines'][:]=[line for line in s[9]['lines'] if not line.startswith(('缺少有效时薪或工时','10 和 12 周仅作时长对照'))]
        s[9]['lines'].append('按相同工时演示 10 或 12 个常规有薪周，只扣所列房租。未计餐费、培训、押金、预扣及其他开支。')
        table=brief.table(s[9],'单独演示','周税前','扣周租后','10 周扣租后','12 周扣租后')
        for e in examples+([review['scheduleExample']] if 'scheduleExample' in review else []):
            def available(n):
                if d.get('rent') is None:
                    return None
                return amount(e['gross'],n)-amount(d['rent'],max(n,d.get('minRentWeeks') or 0))
            table.append([('班表示例' if e is review.get('scheduleExample') else '边界')+f" · {e['hours']:g} h",usd(e['gross']),
                         usd(e['gross']-d['rent'] if d.get('rent') is not None else None),
                         usd(available(10)),usd(available(12))])
    if d.get('rate') and f.get('overtimeRate') and f['overtimeRate']!=amount(d['rate'],1.5):
        s[9]['lines'].append('基础时薪 × 1.5 为 '+usd(amount(d['rate'],1.5))+'，与加班栏 '+usd(f['overtimeRate'])+' 不同。仅作算术对照，核对适用条件、计算基数与版本。')
    if not d.get('rate'):
        checks.insert(0,'未核出可单独使用的基础时薪，暂停工资试算。')
    if f.get('rent') and any(t['key']=='rent' and t['basis']=='unknown' for t in terms) and 'rent' not in ctx['budget'] and not any(
        t['key']=='rent' and t['basis']=='person' and t['value']==f.get('rent') for t in terms):
        checks.append('确认住宿报价是否为每人每周，以及首期何时支付。')
    if any(t['key']=='bonus' for t in terms):
        checks.append('奖金条件和结算日待确认，不计入稳定收入。')
    if f.get('deposit'):
        checks.append('取得押金退款条件与退付日期。')
    if role.get('basis')=='unknown':
        checks.append('暂未归类，请对照岗位正文核实实际工作、工具、培训与转岗边界。')
    if not hist['groups']:
        checks.append('内置档案未匹配同岗，另查同一地点和部门的往季材料。')
    flags=[issue for issue in raw['issues'] if issue['code']=='task_review']
    if flags:
        first=flags[0]
        line=brief.pages(first['pages'])+' · '+first['message']
        checks[:]=[line]+[x for x in checks if x!=line]
        s[1]['lines'][:]=[line]+[x for x in s[1]['lines'] if x!=first['message']]
        if any('移动' in item['message'] for item in flags):
            s[4]['lines'].append('移动、清洗或保养车辆不能直接等同于驾驶。先问是否须本人开车、是否驶上公共道路及是否需要驾照，再让 Sponsor 按实际职责审核。')
        s[4]['lines'].append('请把实际动作、设备种类、是否需驾照、替代岗位及书面职责交给 Sponsor 复核。不能仅凭年龄、培训、职位名称或雇主口头许可判断。')
        brief.link(s[4],'美国国务院 · SWT 禁止安置范围','https://j1visa.state.gov/programs/summer-work-travel/')
        brief.link(s[4],'22 CFR 62.32(h) · 岗位排除条款','https://www.law.cornell.edu/cfr/text/22/62.32')
        brief.link(s[4],'29 CFR 570 Subpart E · 逐类设备和职责','https://www.law.cornell.edu/cfr/text/29/part-570/subpart-E')
        if any('链锯' in item['message'] or '动力锯' in item['message'] for item in flags):
            brief.link(s[4],'29 CFR 570.65 · 相关动力设备','https://www.law.cornell.edu/cfr/text/29/570.65')
        if not ctx.get('questions'):
            s[14]['rows'][0]=['项目 Sponsor','请逐项核准第 1 节标出的职责。可以先移除不允许的任务，再发我经审核的书面岗位说明吗？',
                'Could you review each flagged duty, remove any prohibited tasks and provide the revised, approved job description in writing?']
    if not checks:
        checks.append('核对新人淡周排班、首次发薪日和离职后的住宿期限。')
    s[15]['lines'].append('文件条款、职责和日期来自自动识别。复核项以第 2 项及各节补充为准。下列为试算所用输入，推算与外部行情没有代填空项。')
    rows=brief.table(s[15],'试算输入','数值','来源')
    for k,origin in review['origins'].items():
        page=brief.pages(raw['evidence'].get(k)) if origin in ('复核','自动识别') else ''
        rows.append([brief.label(k),brief.value(k,d[k]),origin+(' · '+page if page else '')])
    return review


def housing(report,ctx):
    """Display alternative leases side by side. Never add alternatives together."""
    s=[None]+report['sections']
    lease,model=report['lease'],report['season']
    usd=brief.usd
    total=lease['total']
    options=lease['options']
    if not lease.get('plans') and any(o.get('basis')=='unknown' and o.get('total') is not None for o in options):
        s[6]['lines'].append('原件未明确计费对象，暂按本人承担全额演算。请核实每人金额。')
    if not options:
        s[6]['lines'][:0]=lease['lines']
    s[6]['lines'].append('先核对本人房源、床位、水电和书面退租条款。提前离职应确认搬离时限、剩余应付款与押金退回条件。')
    if total is None:
        note='住房计费未确认，已暂停按周扣租和净结余计算。请索取本人应付总额及分项付款表。'
    else:
        note='整季房租 '+usd(total)+'，只计一次。'+('各房源择一，先核对付款日期。' if len(options)>1 else '确认本人单价、到期日与早退责任。')
        s[2]['rows'].append(['整季房租',usd(total),brief.pages(lease['pages'])])
    s[1]['lines'].insert(1,note)
    def when(key):
        return {'arrival':'入住时','unknown':'日期待核',None:'日期待核'}.get(key,key)
    if options:
        rows=brief.table(s[6],'房源','到期','项目','金额','依据')
        for i,o in enumerate(options,1):
            ident='方案 '+str(i)
            src=brief.pages(o['pages'])
            if o['deposit'] is not None:
                rows.append([ident,when(o['depositDue']),'押金，另核退款',usd(o['deposit']),src])
            for j,p in enumerate(o['payments'],1):
                rows.append([ident,when(p['due']),'租金记录 '+str(j),usd(p['amount']),brief.pages([p['page']])])
            rows.append([ident,'已对平' if o['complete'] else '待复核','本方案租金合计',usd(o['total']),src])
    for section,lines in model['lines'].items():
        s[int(section)]['lines'].extend(lines)
    if model['rows'] and not s[9]['rows']:
        rows=brief.table(s[9],'演算周期','工时/周','税前','整季房租','餐费','装备','扣列支后','再扣模拟预扣后')
        for r in model['rows']:
            rows.append([str(r['weeks'])+' 周',brief.num(r['hours'])]+
                        [usd(r[k]) for k in ('gross','rent','food','gear','remaining','simulated')])
    if model['flows'] and s[13]['rows']:
        for x in model['flows']:
            s[13]['lines'].append(f"方案 {x['option']} · 第 {x['firstDay']} 天计划发薪，首薪前需备 "+usd(x['beforeFirst'])+
                                  '，全程最高 '+usd(x['peak'])+'（'+x['peakDate']+'）。')
    elif model['flows']:
        rows=brief.table(s[13],'方案','起算日','周数','首薪到账假设','首薪前需备','最高需备','发生日')
        for x in model['flows']:
            rows.append([str(x['option']),x['start'],str(x['weeks']),x['firstDate'],
                         usd(x['beforeFirst']),usd(x['peak']),x['peakDate']])
    if not ctx.get('questions'):
        s[14]['rows'][2]=['住宿与薪资负责人',
            '请发我本人房源的合同，列明总租金、每期到期日、首薪前需付金额和退押条件。提前离职还需付多少，何时搬出？',
            'Could you send the lease for my assigned unit, with rent per person, installments, due dates, amounts due before my first paycheck and deposit refund terms? If I leave early, how much will I owe and when must I move out?']
