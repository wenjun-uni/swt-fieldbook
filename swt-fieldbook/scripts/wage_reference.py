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


def for_season(state,year):
    """Only use a dated rate where the state has announced it."""
    if (state,year)==('ME',2027):
        return dict(state='ME',minimum=15.70,cashMinimum=7.85,noCredit=False,
                    url='https://www.maine.gov/labor/labor_laws/minimumwagefaq/',
                    asOf='2027-01-01',checked=_CHECKED,
                    scope='缅因州劳动部门公布的 2027 年一般标准。现金下限仅供符合抵扣条件的服务岗位参考，另核对市镇和实际职责。')
    return lookup(state)
