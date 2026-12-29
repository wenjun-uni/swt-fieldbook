"""Offline US DOL tipped wage snapshot. No forward projection or federal fallback."""

_URL = 'https://www.dol.gov/agencies/whd/state/minimum-wage/tipped'
_AS_OF = '2026-11-05'
_CHECKED = '2026-12-29'

# Statewide general rate in cents per hour, with no tip credit.
_FULL = {'AK': 1400, 'CA': 1690, 'MN': 1141, 'NV': 1200, 'WA': 1713}

# Combined minimum and employer cash minimum, in cents per hour.
# Omit multiple branches (CT, MT, NJ, NY, OH, OK, OR, WI, WV) and the
# additional earnings condition in HI. Never infer employer size or location.
_CREDIT = {
    'AZ': (1515, 1215), 'AR': (1100, 263), 'CO': (1516, 1214),
    'DE': (1500, 223), 'DC': (1840, 1030), 'FL': (1500, 1198),
    'ID': (725, 335), 'IL': (1500, 900), 'IA': (725, 435),
    'ME': (1510, 755), 'MD': (1500, 363), 'MA': (1500, 675),
    'MI': (1373, 549), 'MO': (1500, 750), 'NH': (725, 327),
    'NM': (1200, 300), 'ND': (725, 486), 'PA': (725, 283),
    'RI': (1600, 389), 'SD': (1185, 593), 'VT': (1442, 721),
    'NE': (1500, 213), 'VA': (1277, 213),
}

# DOL lists the federal pair for these states. Restrict this branch to FLSA
# coverage, especially where state law has a different floor or no coverage.
_FLSA = frozenset('AL GA IN KS KY LA MS NC SC TN TX UT WY'.split())

_NOTES = {
    'DE': '表列小费岗位门槛为月小费超过 30 美元。',
    'NC': '另核对事先告知及每月或每个发薪期签字确认的小费记录。',
    'MI': '表注列明 2027 年 1 月将调薪。',
}


def lookup(state):
    """Return a fresh JSON-ready reference by state abbreviation, or None."""
    if not isinstance(state, str):
        return None
    code = state.strip().upper()
    if code in _FULL:
        total = cash = _FULL[code]
        rule = '按州通用标准，雇主须在小费之外支付全额最低工资。'
    elif code in _CREDIT:
        total, cash = _CREDIT[code]
        rule = '现金下限仅供符合小费抵扣条件的岗位参考。'
    elif code in _FLSA:
        total, cash = 725, 213
        rule = '仅列受 FLSA 保护时的联邦标准，现金下限须满足小费抵扣条件。'
    else:
        return None
    return {
        'state': code, 'minimum': total / 100, 'cashMinimum': cash / 100,
        'noCredit': code in _FULL, 'url': _URL, 'checked': _CHECKED, 'asOf': _AS_OF,
        'scope': (f'仅反映 {_AS_OF} 当日的一般标准。' + rule + _NOTES.get(code, '') +
                  '请按实际工作日期、城市、行业、雇主及学生或培训身份复核。'),
    }


# Dated statewide general-adult schedules, separate from the point-in-time DOL
# table. Bounds are inclusive and deliberately finite. Rates are cents/hour.
_AK = 'https://labor.alaska.gov/lss/forms/Pam100.pdf#page=22'
_ANNUAL = {
    'ME': ('https://www.maine.gov/labor/labor_laws/minimumwagefaq/',
           {2026:(1510,755), 2027:(1570,785)}),
    'MI': ('https://www.michigan.gov/leo/bureaus-agencies/ber/wage-and-hour/frequently-asked-questions/wage-and-hour/minimum-wage-and-overtime-faq',
           {2026:(1373,549), 2027:(1500,630)}),
    'MN': ('https://dli.mn.gov/minwage',
           {2026:(1141,1141), 2027:(1187,1187)}),
    'CA': ('https://www.dir.ca.gov/DIRNews/2026/2026-106.html',
           {2026:(1690,1690), 2027:(1740,1740)}),
    'WA': ('https://www.lni.wa.gov/workers-rights/wages/minimum-wage/',
           {2026:(1713,1713), 2027:(1773,1773)}),
    'RI': ('https://dlt.ri.gov/regulation-and-safety/labor-standards/minimum-wage',
           {2027:(1700,389)}),
    'VA': ('https://doli.virginia.gov/wp-content/uploads/2026/11/Min-Wage-Quick-Guide.pdf#page=1',
           {2027:(1375,213)}),
    'SD': ('https://dlr.sd.gov/employment_laws/minimum_wage.aspx',
           {2027:(1230,615)}),
}
_DATED = {
    'AK': [('2025-07-01','2026-06-30',1300,1300,_AK),
           ('2026-07-01','2027-06-30',1400,1400,_AK),
           ('2027-07-01','2027-12-31',1500,1500,_AK)],
    'FL': [('2025-09-30','2026-09-29',1400,1098,'https://sa14.fl.gov/wp-content/uploads/2025/11/2025-2026-FL-Min-Wage.pdf#page=1'),
           ('2026-09-30','2027-12-31',1500,1198,'https://pinellas.gov/wp-content/uploads/2021/11/min-wage-fla-eng.pdf#page=1')],
}


def periods(state):
    """Dated floors only. 'daily' is the modeled trigger, not an exemption ruling."""
    url, years = _ANNUAL.get(state,(None,{}))
    rows = [(f'{year}-01-01',f'{year}-12-31',total,cash,url)
            for year,(total,cash) in years.items()] or _DATED.get(state,[])
    return [dict(state=state,start=start,end=end,minimum=total/100,cashMinimum=cash/100,
                 noCredit=total==cash,daily=8 if state in ('AK','CA') else None,
                 url=source,checked=_CHECKED,scope='州级一般成人标准')
            for start,end,total,cash,source in rows]


def for_season(state,year):
    """Single-week scenarios use a labeled reference, never a season-wide claim."""
    if year:
        options = [p for p in periods(state) if p['start'][:4]<=str(year)<=p['end'][:4]]
        if options:
            p=options[0]
            ref={k:p[k] for k in ('state','minimum','cashMinimum','noCredit','checked','url')}
            scope=f"仅演示 {p['start']} 至 {p['end']} 的州级一般标准。"
            if len(options)>1:
                scope+='期间届满后费率有变，后段请看逐日试算。'
            scope+='小费另计，不得抵扣。' if p['noCredit'] else '小费现金下限仅适用于符合抵扣条件的班次。'
            return dict(ref,asOf=p['start'],scope=scope)
    return lookup(state)
