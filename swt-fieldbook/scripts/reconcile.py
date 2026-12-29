"""Join independent evidence to the original Offer without overwriting its terms."""
import re
from datetime import date
import brief
import country_window
import contract_check
import source_compare


def read(raw, text, ctx):
    check = contract_check.check(text.split('\f'))
    raw['issues'].extend(check.get('issueDetails', []))
    plan = check['deposit']
    # Preserve the conflicting observations, not a guessed amount in the personal budget.
    if plan.get('conflict') and not raw['lease'].get('suppressWeekly'):
        raw['fields']['deposit'] = None
        raw.pop('depositTerms', None)
    # A generic "work weekends" obligation does not specify each individual day.
    required = []
    for i,page in enumerate(text.split('\f'),1):
        line = ' '.join(page.lower().split())
        if re.search(r'\b(?:weekends?\s*\()?friday\s*(?:through|to|[-–—])\s*sunday\)? (?:are |is )?(?:required|mandatory)\b',line):
            required.append(i)
    check['friSunPages'] = required
    if raw.get('housingScope'):
        scope=check['housingScope']=raw['housingScope']
        check['lines'].insert(0,brief.pages(scope['pages'])+' · '+scope['message'])
        check['issues'].append(scope['message'])
    for page_no,page in enumerate(text.split('\f'),1):
        band=re.search(r'(?i)\bhours (?:between|from) (\d{1,2}) (?:and|to) (\d{1,2}) (?:hours? )?(?:per|a) week\b',' '.join(page.split()))
        if band and 0<int(band[1])<int(band[2])<=80:
            check['scheduledHours']={'low':int(band[1]),'high':int(band[2]),'page':page_no}
            break
    return check


def calendar(fields, context, windows):
    dated = dict(fields)
    if (len(windows)==1 and not fields.get('start') and not fields.get('end')
            and not {'start','end'} & context['fields'].keys()):
        dated.update({k:windows[0].get(k) for k in ('start','end')})
    return country_window.check(dated, context)


def integrate(report, fields, ctx, text):
    s = [None] + report['sections']
    window = report['countryWindow']
    check = report['contractCheck']
    path = report['seasonPath']
    plan = check['deposit']
    s[5]['lines'][:0] = window['lines']
    for link in window['links']:
        brief.link(s[5],link['title'],link['url'])
    if window['block']:
        s[1]['lines'].insert(0,'日期尚不相容或不能唯一确定，先联系 Sponsor。下文的固定报价对照不代表可以按该工期上岗。')
    if check['lines']:
        s[6]['lines'][:0] = check['lines']
    if plan.get('conflict'):
        s[1]['lines'].insert(0,'押金金额有矛盾。签前要取得逐次扣款、清洁费和退款明细，不能将未解释的差额当作收费。')
        if not ctx.get('questions'):
            s[14]['rows'][2]=['住宿及薪资负责人','请列出押金总额、每张工资单扣款、另付金额及可退上限。提前离开如何结算？',
                'Could you itemize the full deposit, each paycheck deduction, any separate payments and the refund cap? What changes if I leave early?']
    rebates=sorted(set(check.get('weeklyRebates',[])))
    if rebates and path.get('weeks'):
        weeks=path['weeks']
        cases='、'.join(f'{brief.usd(amt)} × {weeks} 周 = {brief.usd(amt*weeks)}'+
                       ('（仅见于失去资格条款，争议金额）' if amt in check.get('weeklyRebateExclusions',[]) else '')
                       for amt in rebates)
        s[6]['lines'].append('住房返款单独对照，假设每周都符合条件。'+cases+'。'+
                            ('不同版本互斥，' if len(rebates)>1 else '')+'未确认前按零返款计划，不能再与折后周租叠加。')
    band=check.get('scheduledHours')
    if band:
        line=f"第 {band['page']} 页的排班范围 {band['low']}–{band['high']} 小时/周不等于保底或平均数。"
        if band['high']>40 and fields.get('overtimeAvailable') is False:
            line+='上限超过 40 小时，另栏却写不提供加班。须向薪资部门核清实际班表与计薪依据，未把超出部分当常规收入。'
            s[1]['lines'].insert(1,line)
        s[9]['lines'].insert(0,line)
    if check['friSunPages']:
        s[5]['lines'].append(brief.pages(check['friSunPages'])+' · 周五至周日要求出勤，不能用连续五天的假设漏掉必排日。')
    comparison=source_compare.check(fields,ctx,report['investigation'],path.get('weeks'),text.split('\f'))
    source_compare.integrate(report,comparison)
    report['sourceCompare']=comparison
    # Only return sanitized, locally generated search suggestions. No blind network calls.
    report['verification'] = {
        'window': window['status'],
        'contractAlerts': len(check['issues']),
        'searchLanguages': sorted(set(item['language'] for item in comparison['queries'])),
        'links':len(comparison['links']),
        'reviewed':sum(1 for v in ctx.get('sources',[]) if v.get('compare')),
        'checked':date.today().isoformat()
    }
