"""Supplemental comparisons only. Never turn a disputed bill into a budget."""
from decimal import Decimal as D, ROUND_HALF_UP
import re
import brief
import earnings
import wage_reference
import weekly_grant

usd=brief.usd
DOL='https://www.dol.gov/agencies/whd/'
RULE='https://www.law.cornell.edu/cfr/text/22/62.32'


def cents(value):
    return int((D(str(value))*100).quantize(D('1'),rounding=ROUND_HALF_UP))


def inspect(text,raw,d,ctx):
    f=raw['fields']
    policy=ctx.get('wageCheck') or wage_reference.for_season(f.get('state'),f.get('year'))
    if ctx.get('wageCheck') and policy['state']!=f.get('state'):
        raise ValueError('工资参考州与实际工作州不符。')
    pay=earnings.analyze(text,f,d,raw.get('terms',[]),policy)
    pay['policy']=policy
    raw['issues'].extend(pay['warnings'])
    if not raw.get('lease',{}).get('suppressWeekly') and not raw.get('lease',{}).get('plans'):
        raw['issues'].extend(weekly_grant.analyze(text,f,d))
    # Do not use an already blended rate for a cash-only forecast.
    if any(a['code']=='tips_included' for a in pay['warnings']) and not any(g.get('rate') for g in (ctx['fields'],ctx['budget'],ctx['assumptions'])):
        d.pop('rate',None)
        d['tips']='included'
    raw.setdefault('lease',{})['equipmentDeposit']=raw.get('equipmentDeposit')
    for n,body in enumerate(text.lower().split('\f'),1):
        flat=' '.join(body.split())
        def warn(code,reg,msg):
            if re.search(reg,flat):
                raw['issues'].append(dict(code=code,message=msg,pages=[n]))
        warn('replacement_offer',r'\b(?:sent|receive|given|issued|provided with) (?:a |an )?(?:new|updated|replacement|revised) (?:job )?offer\b|\b(?:both properties|alternate work site)\b',
             '材料提及另一场所或可能重发 Offer。请先与 Sponsor 核实最终门店、雇主、住宿、工资和批准版本。')
        warn('rent_no_payroll',r'\b(?:rent|housing) (?:cannot|can not|may not|must not|will not) be deducted from (?:your |the )?(?:paycheck|wages|payroll|pay check)',
             '房租不从工资里扣。需自行按时付款，向房东确认首付款日期、频率和方式。')
        warn('no_kitchen',r'\b(?:no (?:cooking facilities|kitchen|kitchenette)|cooking is not (?:allowed|permitted))\b',
             '住宿可能不能做饭。确认供餐日、休息日替代餐和晚班可用餐饮，不能只按自炊价格估算。')
        warn('housing_eligibility',r'\bnon[ -]?smokers? only\b|\b(?:housing|landlord|property) (?:unit )?does not (?:allow|permit|accept) smokers',
             '住宿限制吸烟者入住。即使不在屋内吸烟也需先核实资格及替代房源。')
        warn('lease_before_travel',r'\bsign(?:ed)? (?:a |the |your )?(?:housing agreement|lease|rental agreement)\b[^.!?]{0,85}\b(?:before travel\w*|prior to (?:travel\w*|arrival|departure)|before (?:arrival|departure|arriving))',
             '出发前需签住宿协议。先向房东索取合同、分期表、退款条款及收款凭据。')
        warn('exit_deposit',r'(?:quit|terminat\w*|move out|leav\w* early|dismiss\w*)[^.!?]{0,180}(?:no refund|not (?:be )?eligible for a refund|forfeit|lose (?:their |your )?deposit|deposit will not be refunded)',
             '提前搬离或离职等情形可能不退押金，核对解雇、损坏、退房检查与书面退付日。')
        if re.search(r'\b(?:provide|include|receive)s? (?:1|one) meals? (?:a |per |each )day\b',flat) and re.search(r'\b(?:included in (?:the )?(?:price|cost)|free|complimentary)\b',flat):
            raw['lease']['mealDailyPage']=n
    return pay


def comparison(lease,d,meal,pay):
    """Only one bed, one schedule. Alternative bills are mutually exclusive."""
    out={'wait':[],'rents':[],'examples':[],'notes':[]}
    plans=lease.get('plans',[])
    if len(plans)!=1 or len(lease['options'])>1:
        return out
    p=plans[0]
    amount=p['amount']
    if p['personal'] is None or p['personal']<0 or p['kind']=='unknown':
        return out
    options=out['rents']
    def option(name,v):
        if v is not None and v>=0 and not any(cents(v)==cents(o['value']) for o in options):
            options.append(dict(label=name,value=cents(v)/100))
    if p['kind'] in ('reimburse','conditional') and p.get('nominal'):
        option('先付，未收到补贴',p['personal'])
        option('若满足条件并全额到账',p['personal']-p['nominal'])
    else:
        option('按个人分期',p['personal'])
    if p['conflict'] and p['stated'] is not None:
        option('若标价已含减免',p['stated'])
        if p['subsidy']:
            option('若标价未减补贴',p['stated']-p['subsidy'])
    dep=d.get('deposit')
    food=d.get('food') if d.get('food') is not None else meal
    out.update(deposit=dep,food=food)
    note=out['notes'].append
    if dep is not None and p.get('initial') is not None:
        note('若首期与押金同时支付，需 '+usd(dep+p['initial'])+'。首期计入分期，押金另列，具体到期日请核实。')
    if p['kind']=='advance':
        note('垫付若要偿还，个人成本不减少。扣回日期未定时分开核对现金需求。')
    if food is None:
        note('缺餐费依据，暂不合并测算生活开支。')
        return out
    source='输入的餐费' if d.get('food') is not None else '2025 县级每周自付 21 餐示例'
    note(source+' '+usd(food)+'。下列演算不含机票、项目费、交通和其他开销。')
    interval=d.get('payPeriod')
    if (interval and interval<=4 and dep is not None and p['period']=='week'
          and p['kind']!='advance' and not p.get('timingConflict') and not p.get('initial')
          and not (p['subsidy'] and not (p['firstCovered'] or p['subsidyPerPeriod']))
          and not (lease.get('depositTerms') or {}).get('conflict')):
        note('假设押金先付，每周初交租，首薪前无收入。按发薪周期及多等一、两周演示，未确认实际日期。若首薪才扣租，先付项另算。')
        for n in range(interval,interval+3):
            periods=min(n,p['count'])
            full=periods*cents(amount)
            billed=max(0,periods-p['firstCovered'])*(cents(amount)-cents(p['subsidyPerPeriod'] or 0))
            base=cents(dep)+n*cents(food)
            out['wait'].append(dict(weeks=n,rent=billed/100,needs=(base+billed)/100,
                                    fronted=(base+full)/100,payrollOnly=base/100))
    w=d.get('weeks') or p.get('averageWeeks')
    if w and 0<w<=18 and pay['rows'] and not d.get('trainingWeeks'):
        out['weeks']=w
        out['pct']=10 if d.get('pct') is None else d['pct']
        basis='输入周数' if d.get('weeks') else '原件均摊示例'
        note(f"沿用{basis} {w} 周，假设每周同样排班、同样留存小费，逐周模拟预扣 {out['pct']:g}%。仅扣餐费与所选租金，押金另算。实际有薪周数、培训及税额待核。")
        for r in pay['rows']:
            amounts=[((cents(r['after'])-cents(food))*w-cents(o['value']))/100 for o in options]
            out['examples'].append(dict(label=r['label'],remaining=amounts))
    return out


def integrate(report,raw,ctx,d,pay,meal):
    lease=report['lease']
    report['earnings']=pay
    m=report['comparison']=comparison(lease,d,meal,pay)
    s=[None]+report['sections']
    plans=lease.get('plans',[])
    for item in raw['issues']:
        if item['code']=='replacement_offer':
            s[1]['lines'].insert(1,brief.pages(item['pages'])+' · '+item['message'])
        if item['code'] in ('housing_eligibility','lease_before_travel','exit_deposit','weekly_grant','rent_cycle','equipment_deposit','rent_no_payroll','no_kitchen'):
            line=brief.pages(item['pages'])+' · '+item['message']
            if line not in s[6]['lines']:
                s[6]['lines'].append(line)
    recurring(report,raw,ctx,d,meal,pay,s)
    for p in plans:
        s[6]['lines'].extend(t for t in p['lines'] if t not in s[6]['lines'])
        if p['conflict'] and p['difference'] and p['personal'] is not None and p['stated']!=p['gross']:
            msg=brief.pages(p['pages'])+' · 个人分期推算 '+usd(p['personal'])+' 与标价 '+usd(p['stated'])+' 相差 '+usd(p['difference'])+'。签约付款前请对齐个人总额。'
            s[1]['lines'].insert(1,msg)
            report['review']['checks'].insert(1,msg)
    for n,lines in pay['lines'].items():
        s[int(n)]['lines'].extend(lines)
    ot=pay['overtime']
    if ot.get('difference'):
        msg='加班现金时薪表列 '+usd(ot['listed'])+'，按第 13 项前提演算为 '+usd(ot['exampleCash'])+'。须核对实际抵扣、计薪基数和豁免。'
        s[1]['lines'].append(msg)
        report['review']['checks'].append(msg)
    if any(pay['lines'].values()):
        ref=pay.get('policy')
        if ref:
            title=ref['state']+' 工资参考 · '+ref['asOf']
            source='外部复核' if ctx.get('wageCheck') else '离线快照'
            s[9]['lines'].append(f"{title}（{source}，查阅于 {ref['checked']}）。一般标准 "+usd(ref['minimum'])+' / 小时，小费岗位现金参考 '+usd(ref['cashMinimum'])+' / 小时。'+ref['scope'])
            brief.link(s[9],title,ref['url'])
        else:
            s[9]['lines'].append('工作地缺少可单独套用的工资参考。须查当季城市、行业和雇主适用标准。')
        if ref and ref['state']=='MA':
            brief.link(s[10],'马萨诸塞州 · 逐班补差及记录','https://www.mass.gov/guides/pay-and-recordkeeping')
        s[13]['lines'].append('请让 Sponsor 复核同地同岗待遇、当地较高标准、逐班或逐日规定以及实际职责。双周发薪也要分别核对每个工作周。')
        brief.link(s[13],'美国劳工部 · 小费、服务费和抵扣',DOL+'fact-sheets/15-tipped-employees-flsa')
        brief.link(s[13],'美国劳工部 · 加班与正常工资率',DOL+'fact-sheets/56a-regular-rate')
        brief.link(s[13],'美国劳工部 · 小费岗位加班算例','https://webapps.dol.gov/elaws/whd/flsa/otcalc/otExampleTipped725.asp')
        brief.link(s[13],'SWT 待遇与 Sponsor 责任',RULE)
    if pay['rows'] and not s[10]['rows']:
        rows=brief.table(s[10],'单周演算','现金报价','留存小费','若适用需补','税前合计','模拟预扣后')
        for x in pay['rows']:
            rows.append([x['label']]+[usd(x[k]) if x[k] is not None else '未计' for k in ('cash','tips','topUp','gross','after')])
    s[9]['lines'].extend(m['notes'])
    if m['examples'] and not s[9]['rows']:
        rows=brief.table(s[9],str(m['weeks'])+' 周可覆盖其他费用',*[o['label']+' '+usd(o['value']) for o in m['rents']])
        for x in m['examples']:
            rows.append([x['label']]+list(map(usd,x['remaining'])))
    if m['wait']:
        if not s[13]['rows']:
            rows=brief.table(s[13],'等首薪','先付租金','含押金与餐费','若全额先垫','若租金全代扣')
            for x in m['wait']:
                rows.append([str(x['weeks'])+' 周']+[usd(x[k]) for k in ('rent','needs','fronted','payrollOnly')])
        else:
            s[13]['lines'].append('若按分期先付，含餐费和押金，'+'，'.join(f"等 {x['weeks']} 周备 "+usd(x['needs']) for x in m['wait'])+'。')
    if not ctx.get('questions'):
        q=s[14]['rows']
        if (pay['rows'] or pay['quotes'] or d.get('tips')) and q[0][0]!='项目 Sponsor':
            q[0]=['人事与薪资','新人淡周工时和首薪日？小费每班实际留多少、何时发？如何分池、补差、抵扣和核算加班？请给一份去标识工资算例。',
                  'What are slow-week hours and the first payday? How much in tips do new hires keep per shift, and when are tips paid? Could you show an anonymized example of pooling, make-up pay, tip credits and overtime?']
        if plans:
            items=' / '.join(usd(o['value']) for o in m['rents'])
            amounts='（'+items+'）' if len(m['rents'])>1 else ''
            q[2]=['房东与雇主','请确认我的总租金'+amounts+'、每期日期、首款是否抵租及补贴由谁先付。若提前离职，还欠多少、何时搬出、押金如何退？',
                  'Please confirm my total rent'+(' ('+items+')' if amounts else '')+', due dates, whether the initial payment counts toward rent and who pays any subsidy upfront. If I leave early, what will I owe, when must I move and how much deposit is refundable?']


def audit(report,page_count):
    pay=report['earnings']
    pages=[q['page'] for q in pay['quotes']]
    for plan in report['lease'].get('plans',[]):
        pages.extend(plan['pages'])
        if cents(plan['amount'])*plan['count']!=cents(plan['gross']):
            raise ValueError('分期原价合计核对失败。')
    if any(not 1<=n<=page_count for n in pages):
        raise ValueError('分期或小费页码超出原件。')
    for row in pay['rows']:
        if sum(cents(row[k] or 0) for k in ('cash','tips','topUp'))!=cents(row['gross']):
            raise ValueError('小费与补差重复或单项舍入不符。')
    for row in report['comparison']['wait']:
        if cents(row['needs'])!=cents(row['rent'])+cents(row['payrollOnly']):
            raise ValueError('首薪垫款核对失败。')


def recurring(report,raw,ctx,d,meal,pay,s):
    lease=report['lease']
    cycle=lease.get('cycle')
    if d.get('deposit')==0 and not lease.get('equipmentDeposit'):
        s[13]['lines']=[line.replace('押金未退、首薪推迟','首薪推迟') for line in s[13]['lines']]
    gear=lease.get('equipmentDeposit')
    m=report['comparison']
    if gear:
        label='装备押金 '+usd(gear['amount'])
        if d.get('deposit') is not None:
            both=cents(d['deposit'])+cents(gear['amount'])
            m['bothDeposits']=both/100
            label+=' 与住房押金 '+usd(d['deposit'])+' 分列。若同时交，合计暂占 '+usd(both/100)
        s[9]['lines'].append(label+'。装备押金另算，若全损还要从预算余额扣除。已填入其他支出的部分不要再扣。')
        if not ctx.get('questions'):
            s[14]['rows'][2]=['人事与房东','请分别确认制服或装备押金与房屋押金的收款人、到期日、能否退还及退款日期。首期房租何时支付？',
                'Who collects the equipment or uniform deposit and the housing deposit? When is each due, how much is refundable and when will I receive each refund? When is the first rent payment due?']
    daily=lease.get('mealDailyPage')
    if daily:
        note=brief.pages([daily])+' · 住宿说明提到每天一餐已含。先核实只限上班日还是七天都有。'
        if meal:
            note+='若七天都可用，按县级模型另付 14 餐约 '+usd(meal*14/21)+' / 周。未自动冲减个人预算。'
        s[8]['lines'].insert(0,note)
    if cycle and d.get('rent')!=cycle['weekly']:
        s[9]['lines'].append('当前预算与原件周费不同，原件分次扣款例子停止套用。')
    if cycle and not lease.get('suppressWeekly') and d.get('rent')==cycle['weekly']:
        n=cycle['weeks']
        first=report['sections'][0]
        pace=d.get('payPeriod')
        prefix=brief.pages(cycle['pages'])+' · '
        if pace:
            prefix+=('每周发薪' if pace==1 else f'每 {pace} 周发薪')+'，'
        detail=prefix+f"每 {n} 周"+('从工资扣租 ' if cycle['payroll'] else '付租 ')+usd(cycle['amount'])+'。'
        if d.get('rate') and d.get('hours') and not d.get('trainingWeeks'):
            wage=earnings.cents(D(str(d['rate']))*D(str(d['hours'])))
            if pace==1 and cycle['payroll']:
                m['checkPair']={'before':wage,'deducted':(cents(wage)-cents(cycle['amount']))/100,
                                'average':(cents(wage)-cents(d['rent']))/100}
                pct=d.get('pct') if d.get('pct') is not None else 10
                after=earnings.cents(D(str(wage))*(1-D(str(pct))/100))
                m['checkPair'].update(pct=pct,regularAfter=after,deductedAfter=(cents(after)-cents(cycle['amount']))/100)
                s[9]['lines'].append(f"若模拟预扣 {pct:g}%，未扣租的一周剩 "+usd(after)+'，扣租周剩 '+usd(after-cycle['amount'])+'，均未扣餐费及其他开销。')
                detail+='若每周工时相同，未扣租的一周为 '+usd(wage)+'，扣租周剩 '+usd(m['checkPair']['deducted'])+'。均未扣税、餐费等。'
        first['lines']=[v.replace('扣周租后','按周均摊房租后') for v in first['lines']]
        first['lines'].insert(1,detail)
        s[9]['lines'].append(detail+'周均成本不能代替每次到账金额。首扣日和不足整周期的尾款待确认。')
        if not ctx.get('questions'):
            s[14]['rows'][2]=['人事与房东',f'每 {n} 周收租 '+usd(cycle['amount'])+'，首次和最后一次分别何时扣？少住几天会按天退吗？休息日供餐吗？',
                f"Rent is {usd(cycle['amount'])} every {n} weeks. When are the first and final charges? Are partial periods prorated and are meals available on days off?"]
    if any(i['code']=='replacement_offer' for i in raw['issues']) and not ctx.get('questions') and s[14]['rows'][0][0]!='项目 Sponsor':
        s[14]['rows'][2]=['项目 Sponsor','最终工作点和住宿分别在哪？请提供获批的最后版本、每期房租和首次扣款日。','Which worksite and housing are approved? Please send the final offer, rent per payment and first deduction date.']
    if any(i['code']=='tip_mixed' for i in pay['warnings']):
        for row in s[2]['rows']:
            if row[0]==brief.label('tips'):
                row[1]='表列'+row[1]+'，另有不同工位说明，待核'
        s[9]['lines'].insert(0,'小费资格随岗位或工位变化，表格与正文需分开核实。所有收入演算先按不另加小费。')
        if not ctx.get('questions') and s[14]['rows'][0][0]!='项目 Sponsor':
            s[14]['rows'][0]=['人事与薪资','两种职责如何分班？哪些班有小费、是否分池？淡周能排几小时？加班怎样批准和计算？',
                'How are shifts split between duties? Which shifts receive tips, are tips pooled, how many hours are typical in slow weeks, and how is overtime approved and calculated?']
