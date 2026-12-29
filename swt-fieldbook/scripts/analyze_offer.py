"""Build one private, portable decision report from one SWT attachment."""
import argparse
from datetime import date
import json
import math
from pathlib import Path
import re
from urllib.parse import urlsplit, unquote

import economy
import brief
import calendar_check
import history
import market
import offer_reader
import roles
import logistics
import conditions
import review
import stress
import season
import settlement
import narrative
import pay_calendar
import season_path
import investigate
import portable_pdf
import reconcile
import report_checks
import assignment_pay

BASE = Path(__file__).resolve().parents[1]
SOURCE_KEYS = {'fields','pages','assumptions','budget','county','profile','sources','notes','windows','excludeSignals','questions','wageCheck','payCalendar','shiftHours','country','offerTerms','rotation','payComponents'}
COST_KEYS = set(stress.LABELS) | {'rentTiming','tips','arrivalDate'}
STRINGS = {'arrivalDate','employer','role','city','state','english','start','end','earliestStart','latestStart','earliestEnd','latestEnd'}
PERSONAL = r'@|https?://|\b\d{3}[- .]\d\d[- .]\d{4}\b|(?:\+?\d[ .()\-]*){9,}|\b(?:passport|sevis|ssn|social security|e-?mail|name of employee)\b'


def clean(s, limit=460):
    if not isinstance(s,str) or not s.strip() or len(s)>limit or re.search(PERSONAL,s,re.I):
        raise ValueError('补充信息过长、为空或疑含个人标识，请仅传脱敏的简短事实。')
    return ' '.join(s.split())


def valid_url(url):
    a=urlsplit(url)
    decoded=unquote(unquote(url))
    if (re.search(r'(?i)(?:[?&#;]|^)(?:[a-z_-]*(?:token|signature|password|secret|api_key|email|phone)|key|name|auth)=',decoded)
            or re.search(r'[^/\s@]+@[^/\s@]+\.[a-zA-Z]{2,}',decoded)
            or any(ord(c)<32 for c in decoded)):
        raise ValueError('来源不能包含个人标识或私密参数。')
    if (a.scheme!='https' or not a.hostname or a.username or a.password or len(url)>520
        or re.search(r'[\s<>"\\]|[?&](?:token|signature|key|email|name)=',url,re.I)):
        raise ValueError('来源须为公开、无个人标识的 HTTPS 链接。')
    return url


def check_input(k,v):
    if v is None:
        return None
    if k in STRINGS:
        s=clean(v,125)
        if k in STRINGS-{'employer','role','city','state','english'}:
            return date.fromisoformat(s).isoformat()
        return s.upper() if k=='state' else s
    if k=='rentTiming' and v in ('weekly','payroll'):
        return v
    if k=='overtimeAvailable' and type(v) is bool:
        return v
    if k=='tips' and (type(v) is bool or v=='included'):
        return v
    if (k in ('rentTiming','tips','overtimeAvailable') or k=='minimumAge' and (type(v)!=int or not 14<=v<=65) or k=='seasonAverageMinimum' and (type(v) not in (int,float) or v>168) or type(v) not in (float,int) or not math.isfinite(v) or
        not 0<=v<=1000000 or round(v,2)!=v or k in stress.HOURS and v>168 or
        k in stress.INTEGER_MAX and (int(v)!=v or v>stress.INTEGER_MAX[k] or not v and k not in ('minRentWeeks','trainingWeeks')) or
        k=='rate' and not v or k=='pct' and v>=100 or k=='year' and not (2000<=v<=2100 and int(v)==v)):
        raise ValueError('需核对字段 '+k+' 的类型或范围。')
    return int(v) if k in stress.INTEGER_MAX or k=='year' else v


def validated(c):
    if not isinstance(c,dict) or set(c)-SOURCE_KEYS:
        raise ValueError('请使用 references/automatic.md 中的补充字段。')
    for group,whitelist in [('fields',set(offer_reader.KEYS)),('budget',COST_KEYS),('assumptions',COST_KEYS)]:
        if not isinstance(c.get(group,{}),dict) or set(c.get(group,{}))-whitelist:
            raise ValueError('未识别的 '+group+' 字段。')
        c[group]={k:check_input(k,v) for k,v in c.get(group,{}).items()}
    if set(c['assumptions']) & set(c['budget']):
        raise ValueError('本人输入与假设不能重复填写同一字段。')
    if c.get('county') and not re.fullmatch(r'\d{5}',c['county']):
        raise ValueError('居住县需五位 FIPS。')
    if 'country' in c:
        c['country']=clean(c['country'],90)
    if 'wageCheck' in c:
        v=c['wageCheck']
        if not isinstance(v,dict) or set(v)!={'state','minimum','cashMinimum','url','scope','asOf','checked','noCredit'}:
            raise ValueError('工资复核须提供州、两种时薪、抵扣资格、适用范围及带日期的来源。')
        for k in ('minimum','cashMinimum'):
            v[k]=check_input(k,v[k])
        if (not v['minimum'] or not v['cashMinimum'] or v['cashMinimum']>v['minimum']
                or type(v['noCredit'])!=bool or v['noCredit']!=(v['minimum']==v['cashMinimum'])
                or not re.fullmatch('[A-Z]{2}',str(v['state']))):
            raise ValueError('工资复核的现金下限、州或抵扣口径有误。')
        for k in ('asOf','checked'):
            v[k]=date.fromisoformat(v[k]).isoformat()
        valid_url(v['url'])
        v['scope']=clean(v['scope'])
    if 'questions' in c:
        q=c['questions']
        if not isinstance(q,list) or len(q)!=3 or any(not isinstance(row,list) or len(row)!=3 for row in q):
            raise ValueError('需三组核实对象与双语问题。')
        for owner,zh,en in q:
            clean(owner,80)
            if not re.search('[一-龥]',clean(zh)) or not re.search('[a-zA-Z]',clean(en)):
                raise ValueError('每个问题须有中英文版本。')
    profile=c.get('profile',{})
    if not isinstance(profile,dict) or set(profile)-{'goal','english','physical','late','car','loss','limit'}:
        raise ValueError('未识别的个人偏好。')
    for k,v in profile.items():
        if k in ('late','car'):
            if type(v) is not bool:
                raise ValueError('请用 true 或 false 表示可否晚班及是否有车。')
        elif k=='loss':
            check_input(k,v)
        else:
            clean(v,130)
    for kind in ('notes','sources'):
        entries=c.get(kind,[])
        if not isinstance(entries,list):
            raise ValueError('notes 和 sources 需要数组。')
        for a in entries:
            if not isinstance(a,dict) or type(a.get('section'))!=int or not 1<=a['section']<=15:
                raise ValueError('请给每项证据指定 1–15 之间的章节号。')
            clean(a['fact'])
            if kind=='sources':
                valid_url(a['url'])
                clean(a['title'],100)
                date.fromisoformat(a['date'])
            else:
                clean(a['ref'],95)
    return c


def create(path,context=None,online=False):
    ctx=validated(context or {})
    raw=offer_reader.read_offer(path)
    training=bool(re.search(r'(?i)\b(?:fictional (?:training |sample )?(?:offer|employer|job)|no real job or housing offer)\b|虚构(?:岗位|雇主|合同)',raw.get('text','')))
    if training:
        online=False
    contract=raw.setdefault('lease',{})
    blocked=contract.get('suppressWeekly',False)
    if blocked and any(ctx[k].get(field) is not None for k in ('fields','assumptions','budget')
                       for field in ('rent','minRentWeeks','rentTiming')):
        raise ValueError('检测到非周租或租约冲突，请移除逐周计租输入。先核对整季合同与付款表。')
    f,issues,ev=raw['fields'],raw['issues'],raw['evidence']
    for k,v in f.items():
        if k not in STRINGS and v is not None:
            try:
                f[k]=check_input(k,v)
            except ValueError:
                f[k]=None
                issues.append(dict(code='invalid_'+k,message=brief.label(k)+' 超出可计算范围，暂未采用。',pages=ev.get(k,[])))
        if k in STRINGS and v and (len(v)>125 or re.search(PERSONAL,v,re.I)):
            f[k]=None
            issues.append(dict(code='privacy',message='已隐藏疑含个人标识的字段，请以公开简称核对。',pages=[]))
    for k,v in ctx['fields'].items():
        if f.get(k) is not None and f[k]!=v:
            issues.append(dict(code='review_'+k,message=brief.label(k)+' 人工复核与自动识别有差异，按复核标记处理。',pages=ev.get(k,[])))
        f[k]=v
        pg=ctx.get('pages',{}).get(k,[])
        if not isinstance(pg,list) or any(type(x)!=int or x<1 or x>raw['pages'] for x in pg):
            raise ValueError('复核页码不在原件范围内。')
        ev[k]=pg
    if 'rate' in ctx['fields'] and 'trainingRate' not in ctx['fields'] and 'trainingRate' in ev and any(i['code']=='review_rate' for i in issues):
        f['trainingRate']=None
    if 'year' in ctx['fields']:
        raw['yearBasis']='原件人工复核'
    if ctx['fields']:
        issues[:]=[i for i in issues if i['code']!='missing_fields' and not (i['code']=='weekly_mismatch' and set(ctx['fields'])&{'hours','rate','weekly'})]
    if not any({'rate','tips'} & set(ctx[k]) for k in ('fields','budget','assumptions')):
        basis=assignment_pay.basis(raw['text'].split('\f'),f)
        if basis:
            raw['assignmentBasis']=dict(basis,originalPages=ev.get('rate',[]),originalTips=f.get('tips'))
            f['rate']=basis['rate']
            ev['rate']=[basis['page']]
            if basis['tipped'] is not None:
                f['tips']=basis['tipped']
                ev['tips']=[basis['page']]
    if all(f.get(k)!=None for k in ['rate','hours','weekly']) and f.get('tips') is False:
        diff=round(f['rate']*f['hours']-f['weekly'],2)
        if diff and not any(i['code']=='weekly_mismatch' for i in issues):
            issues.append(dict(code='weekly_mismatch',message=f'计划工时与周薪栏相差 ${abs(diff):g}，须确认计算口径。',pages=ev.get('weekly',[])))
    text=raw.pop('text')
    if f.get('rent') and 'rent' not in ctx['fields'] and re.search(r'(?i)(?:rent|housing cost|cost per week)[^\n]{0,65}(?:per\s+(?:room|unit|apartment|house)\b|/room\b)',text):
        f['rent']=None
        issues.append(dict(code='per_room',message='租金可能按整房计价，未作为个人周租。请确认每人应付额。',pages=ev.get('rent',[])))
    conditions.details(text,raw)
    consistency=reconcile.read(raw,text,ctx)
    parts=contract['depositTerms']=raw.get('depositTerms',{})
    travel=logistics.inspect(text,f)
    for issue in travel['issues']:
        existing=next((a for a in issues if a['code']==issue['code'] and a['message']==issue['message']),None)
        if existing:
            existing['pages']=sorted(set(existing['pages']+issue['pages']))
        else:
            issues.append(issue)
    role=roles.evaluate(f,text)
    for n,lines in travel['lines'].items():
        travel['lines'][n]=[line for line in lines if line not in ctx.get('excludeSignals',[])]
    for n,signals in role['signals'].items():
        role['signals'][n]=[line for line in signals if line not in ctx.get('excludeSignals',[])]
    catalogue=market.read('employers')
    exact=next((r for r in catalogue if r['id']==raw.get('catalogueId')),None)
    location={k:f.get(k) for k in ('state','city','employer','role')}
    if exact:
        for k in location:
            if k not in ctx['fields']:
                location[k]=exact[k]
    local={}
    if location['city'] and location['state']:
        try:
            local=market.query(location['state'],location['city'],location.get('employer') or '',location.get('role') or '',county=ctx.get('county',''))
        except ValueError:
            issues.append(dict(code='location',message='州、市或居住县待核，暂停匹配当地价格。',pages=[]))
    hits=local.get('公开岗位候选',[]) if f.get('employer') and f.get('role') else []
    if exact:
        # File identity establishes the archive link only. Never substitute its financial terms.
        hits=[exact]
    hist=history.compare(hits,catalogue,online=online)
    if exact:
        hist['notes'].insert(0,'上传 PDF 与目录中 '+str(exact['year'])+' 年的'+('异价附件' if raw.get('alternate') else '公开原件')+'文件摘要完全相同。仅用于定位同一档案，历史金额不会代填个人条件。')
    region=market.read('regions').get(f.get('state'),{})
    dates=dict(ctx.get('windows',{}))
    if f.get('start') and f.get('end'):
        dates.setdefault('offer',[f['start'],f['end']])
    cal=None
    if dates:
        try:
            cal=calendar_check.compare(dates)
        except ValueError:
            issues.append(dict(code='dates',message='日期顺序或格式不明，暂停交集计算。',pages=[]))
    window=reconcile.calendar(f,ctx,travel['windows'])
    data={k:f[k] for k in f if k in COST_KEYS and f[k]!=None}
    data.update(ctx['assumptions'])
    data.update(ctx['budget'])
    facts=narrative.inspect(text,raw,ctx)
    training_price=f.get('trainingRate') if f.get('trainingRate') is not None or 'trainingRate' in ctx['fields'] else facts.get('trainingRate')
    training_length=data.get('trainingWeeks')
    if training_price is not None and training_length and training_price!=data.get('rate'):
        data.pop('trainingWeeks',None)
        issues.append(dict(code='training',message='培训时薪与参考时薪不同，须按实际分期另算。',pages=ev.get('trainingRate',[])))
    if data.get('tips')=='included':
        data.pop('rate',None)
    if contract.get('total') is not None:
        data['seasonRent']=check_input('seasonRent',contract['total'])
    if blocked and contract.get('deposit') is not None and data.get('deposit')!=contract['deposit']:
        raise ValueError('输入押金与合同不同，请先核实金额。模拟押金不退时请改填 refund。')
    if parts and data.get('deposit')!=parts['total']:
        raise ValueError('押金与原件拆分总额不一致。请先确认本人租约后再测算。')
    if parts and data.get('refund') is not None and (parts.get('conflict') or data['refund']>parts['refundCap']):
        raise ValueError('预计退款高于原件上限或押金条款冲突，请先核实。')
    model=pay_calendar.model(dict(f,rate=data.get('rate'),tips=data.get('tips')),ctx)
    first=pay_calendar.single_reference(model)
    if first and not ctx.get('wageCheck'):
        ctx=dict(ctx,wageCheck=first)
    pay=settlement.inspect(text,raw,data,ctx)
    if stress.contract_overtime(raw,data,pay):
        data['applyWeeklyOT']=True
    if contract.get('cycle'):
        data.pop('rentTiming',None)  # A multi-week debit cannot use the weekly cash calendar.
    # The legacy daily simulator models upfront deposits only. Preserve its
    # seasonal totals, but never present its opening balance for payroll plans.
    deposit_plan=consistency['deposit']
    payroll_deposit=deposit_plan.get('excludeBeforeFirst') or deposit_plan.get('conflict')
    finance=stress.analyze(dict(data,firstPayDay=None) if payroll_deposit else data)
    if blocked and 'seasonRent' not in data:
        finance['missing']=['个人租约金额' if s==stress.LABELS['rent'] else s for s in finance['missing']]
        finance['notes']=[s for s in finance['notes'] if '暂以在岗周数计租' not in s]
    report=brief.build(raw,ctx,local,region,hist,role,data,finance,cal)
    report['review']=review.integrate(raw,ctx,report,role,travel,data,hist)
    report['lease']=contract
    report.update(contractCheck=consistency,countryWindow=window)
    if parts:
        entry=next(i for i in issues if i['code'] in ('deposit_limit','deposit_breakdown'))
        msg=brief.pages(entry['pages'])+' · '+entry['message']
        report['sections'][5]['lines'].insert(0,msg)
        if not parts['conflict']:
            report['sections'][12]['lines'].append('押金全损与按上限退还两种结果相差 '+brief.usd(parts['refundCap'])+'。退付日期未定时不能拿它支付眼前的账单。')
            if not ctx.get('questions') and not blocked:
                report['sections'][13]['rows'][2]=['住宿负责人',
                    '押金什么时候交？哪些费用不退？提前搬走、离职或被解雇时还能退多少，何时到账？',
                    'When is the deposit due, which charges are nonrefundable, and what refund and timeline apply if I move out early, quit or am dismissed?']
    meal=(local.get('居住县开销') or {}).get('2025年假设每周自付21餐')
    if not payroll_deposit and data.get('deposit') and not parts.get('conflict') and not contract.get('cycle') and data.get('rent') and data.get('payPeriod') and finance['base']['reserve'] is None:
        period=data['payPeriod']
        weekly_food=data.get('food') if data.get('food') is not None else meal
        if weekly_food is not None and period<=4:
            basis='输入餐费' if data.get('food') is not None else '县级餐费情景'
            weekly=weekly_food+(0 if data.get('rentTiming')=='payroll' else data['rent'])
            bills='仅先垫餐费' if data.get('rentTiming')=='payroll' else '租餐均先付'
            advance=data['deposit']
            gear=contract.get('equipmentDeposit')
            deposits='住房押金'
            if gear:
                advance+=gear['amount']
                deposits='住房与装备两笔押金'
            clause=f"{basis}每周 "+brief.usd(weekly_food)+'。若'+deposits+'先交、'+bills+'，等首薪 '
            clause+='，'.join(str(n)+' 周需 '+brief.usd(advance+weekly*n) for n in [period,period+1])
            report['sections'][8]['lines'].append(clause+'。仅列这些项目，不代表首薪日或最低备款。')
    if blocked:
        report['season']=season.analyze(contract,f,data,food=meal,terms=raw.get('terms',[]),windows=travel['windows'])
        review.housing(report,ctx)
    settlement.integrate(report,raw,ctx,data,pay,meal)
    report.update(date=date.today().isoformat(),data=data,finance=finance,
                  assumedFields=sorted(ctx['assumptions']))
    narrative.integrate(report,facts,ctx)
    model['rate']=data.get('rate')
    pay_calendar.integrate(report,model)
    dated=dict(data,trainingWeeks=training_length)
    path_result=season_path.analyze(f,dated,ctx,report,travel['windows'],meal)
    season_path.integrate(report,path_result)
    plan=investigate.plan(f,local,hist,ctx,online=online)
    report['investigation']=plan
    investigate.integrate(report,plan)
    investigate.check_context(report,raw,text,ctx)
    reconcile.integrate(report,f,ctx,text)
    report_checks.integrate(report,raw,ctx,text)
    report['shuttle']=travel.get('shuttle')
    economy.mark(report,online,training)
    report['audit']=audit(report,raw,hist,ctx)
    report["audit"].append(report_checks.audit(report))
    verification=report['verification']
    report['audit'].append(f"跨条款提示 {verification['contractAlerts']} 项。对话另附结构化对照 {verification['reviewed']} 条。检索建议不代表已核实，官网与合同应按适用对象分别看。")
    report['audit'].append('本次核算 · 正文条款 '+str(len(facts['items']))+' 项，分段工时情景 '+str(len(path_result['cases']))+' 档。'+plan['archive']['status']+'。')
    topics=plan['topics']
    pending=[t['label'] for t in topics if not (t['sourceCount'] or t['gaps'])]
    report['audit'].append('未提供专项来源或未说明查证结果的主题 · '+('、'.join(pending) if pending else '无。仍需逐项确认来源能支持结论。'))
    return dict(status=raw['status'],pages=raw['pages'],fields=f,evidence=ev,issues=issues,report=report,
                contractFacts=raw.get('contractFacts',{}),lease=contract,earnings=pay,terms=report["review"]["terms"],windows=travel["windows"],activities=report["review"]["activities"])


def audit(report,raw,hist,ctx):
    sections=report['sections']
    if len(sections)!=15 or any(not s['lines'] and not s['rows'] for s in sections):
        raise ValueError('报告缺少必要章节。')
    for s in sections:
        if any(len(row)!=len(s['headers']) for row in s['rows']):
            raise ValueError('报告表格列数不符。')
        for link in s['links']:
            valid_url(link['url'])
    if len(sections[13]['rows'])<3 or len(sections[2]['rows'])<sum(len(g['rows']) for g in hist['groups']):
        raise ValueError('需核实双语问题或档案引用。')
    for row in report['finance']['cases']:
        if row['net'] is not None and abs(row['net']-(row['after']-row['totalCost']))>.005:
            raise ValueError('结余未通过核算。')
    missing=[brief.label(k) for k in ('employer','role','city','state','rate','hours','rent') if raw['fields'].get(k) is None]
    contract=report['lease']
    if contract.get('suppressWeekly'):
        if report['data'].get('rent') is not None or report['data'].get('seasonRent')!=contract['total']:
            raise ValueError('计价单位冲突，暂停输出。')
        if contract['total'] is not None:
            missing.remove(brief.label('rent'))
        else:
            missing[missing.index(brief.label('rent'))]='个人租约金额'
        for opt in contract['options']:
            if any(not 1<=p<=raw['pages'] for p in opt['pages']):
                raise ValueError('房源页码超出原件。')
            summed=sum(round(x['amount']*100) for x in opt['payments'])
            if opt['complete'] and (opt['total'] is None or summed!=round(opt['total']*100)):
                raise ValueError('房源付款表未对平。')
    settlement.audit(report,raw['pages'])
    if any(not 1<=p<=raw['pages'] for item in report['narrative']['items'] for p in item['pages']):
        raise ValueError('正文核对页超出原件。')
    rv=report['review']
    for row in rv['terms']+rv['windows']:
        if not 1<=row['page']<=raw['pages']:
            raise ValueError('自动识别的材料页码超出原件。')
    for item in rv['activities']:
        if any(not 1<=page<=raw['pages'] for page in item['pages']):
            raise ValueError('职责页码超出原件。')
    for row in rv['examples']:
        if row['afterRent'] is not None and abs(row['gross']-report['data']['rent']-row['afterRent'])>.005:
            raise ValueError('周租试算校验失败。')
    checks=hist['checks']
    ok=sum(q['status']=='PDF 与核对版本相同' for q in checks)
    return ['已检查 15 项结构、双语问法、档案行数与可算情景的收支恒等式。仍须复核原件和个人限制。',
            f"初读留存 {len(rv['terms'])} 项条款、{len(rv['activities'])} 项职责线索和 {len(rv['windows'])} 组日期，已检查页码范围。请对照原件确认语义。",
            '关键字段待确认 · '+('、'.join(missing) or '无空项，仍需核对矛盾和适用期'),
            f'档案在线比对 {len(checks)} 份，PDF 一致 {ok} 份。'+
            (f"另附对话核查来源 {len(ctx['sources'])} 条，核对时间见各项。" if ctx.get('sources') else '未附助手独立网页核查记录。公开目录另列，须补查当季条款。')]


def render(report):
    template=(BASE/'assets'/'offer-report.html').read_text(encoding='utf-8')
    if template.count('__REPORT_DATA__')!=1:
        raise ValueError('报告模板不完整。')
    body=json.dumps(report,ensure_ascii=False,allow_nan=False).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
    return template.replace('__REPORT_DATA__',body)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('offer',type=Path)
    p.add_argument('--context',type=Path)
    modes=p.add_mutually_exclusive_group()
    modes.add_argument('--economy',action='store_true',help='本机生成完整报告，控制台只返回短摘要。需 --out，与 --online 互斥。')
    modes.add_argument('--online',action='store_true',help='复核内置公开原件并查询公开岗位目录，不发送附件')
    p.add_argument('--out',type=Path,help='输出目录，拒绝覆盖已有报告')
    p.add_argument('--pdf',action='store_true',help='用本机浏览器在输出目录另存 PDF')
    args=p.parse_args()
    if args.economy and not args.out:
        p.error('--economy 需要 --out 指定本次报告目录。')
    if args.pdf and not args.out:
        p.error('--pdf 需要 --out 指定本次报告目录。')
    if not args.offer.is_file():
        p.error('请指定本人提供的 Offer 文件。')
    try:
        ctx=json.loads(args.context.read_text(encoding='utf-8-sig')) if args.context else {}
        result=create(args.offer,ctx,args.online)
        if args.out:
            if args.economy and (args.out/'brief.txt').exists():
                raise FileExistsError
            html=render(result['report'])
            args.out.mkdir(parents=True,exist_ok=True)
            with (args.out/'report.html').open('x',encoding='utf-8') as dest:
                dest.write(html)
            if args.pdf:
                result['pdf']=portable_pdf.export(html,args.out)
        if args.economy:
            with (args.out/'brief.txt').open('x',encoding='utf-8') as dest:
                dest.write(economy.handoff(result))
            print(economy.encode(economy.compact(result)))
        else:
            print(json.dumps(result,ensure_ascii=False,allow_nan=False))
    except FileExistsError:
        p.error('报告已存在，请指定新的输出目录。')
    except (KeyError,TypeError,AttributeError,OverflowError):
        p.error('请检查补充信息必填项及格式。')
    except (OSError,ValueError,ArithmeticError) as error:
        p.error(str(error))


if __name__=='__main__':
    main()
