"""Calendar screening only. Never infer a student's applicable chart row from language."""
import calendar
from datetime import date, timedelta
import json
from pathlib import Path

import calendar_check


_TABLE = json.loads((Path(__file__).resolve().parents[1] / 'references' /
                     'country-2027.json').read_text(encoding='utf-8'))
_RULE = 'https://www.ecfr.gov/current/title-22/chapter-I/subchapter-G/part-62/subpart-B/section-62.32'
_KEYS = ('earliestStart', 'latestStart', 'earliestEnd', 'latestEnd')
_ALIASES = {'中国大陆': 'cn', '中國': 'cn', '中国内地': 'cn', 'chn': 'cn',
            '中国香港': 'hk', '中国澳门': 'mo', 'macao': 'mo', '中国台湾': 'tw',
            'uk': 'gb', 'indonesia': 'id', '印尼': 'id', '澳洲': 'au', 'viet nam': 'vn',
            'czechia': 'cz', 'türkiye': 'tr', 'north macedonia': 'mk'}
_DAY = timedelta(days=1)


def _date(value):
    day = date.fromisoformat(value)
    if day.isoformat() != value or not 1900 <= day.year <= 2200:
        raise ValueError('日期须为 YYYY-MM-DD。')
    return day


def _limit(day):
    """Four calendar months, not a flat number of days. Sponsor confirms the boundary."""
    y, m = day.year + (day.month + 3) // 12, (day.month + 3) % 12 + 1
    return date(y, m, min(day.day, calendar.monthrange(y, m)[1]))


def over_limit(start, end):
    return _date(end) > _limit(_date(start))


def _offer(fields, known):
    """A signed date pair is indivisible. Never auto-truncate it to rescue a match."""
    values = [fields.get(k) for k in _KEYS]
    for i, key in enumerate(('start', 'end')):
        fixed = fields.get(key)
        if 'offer' in known:
            if fixed and fixed != known['offer'][i]:
                raise ValueError('两处岗位日期不一致。')
            fixed = known['offer'][i]
        if fixed:
            values[i*2:i*2+2] = [fixed, fixed]
    if not all(values):
        return None
    a, b, c, d = map(_date, values)
    if a > b or c > d or a > d:
        raise ValueError('日期顺序不符。')
    return a, b, c, d


def _changed(fields, known):
    """Check fixed dates against the quoted ranges before replacing their endpoints."""
    differences = []
    for i, (key, title) in enumerate((('start', '开工'), ('end', '结束'))):
        value = known['offer'][i] if 'offer' in known else fields.get(key)
        if not value:
            continue
        low, high = (fields.get(k) for k in _KEYS[i*2:i*2+2])
        if (low and _date(value) < _date(low)) or (high and _date(value) > _date(high)):
            differences.append(f'{title}日 {value} 超出原件范围 {_span(low or "未列", high or "未列")}')
    return differences


def _contains(outer, inner):
    # All dates were validated in canonical YYYY-MM-DD form.
    return outer[0] <= inner[0] and inner[1] <= outer[1]


def _fit(offer, limits):
    """Project feasible start/end dates separately. Different rows are never joined."""
    a, b, c, d = offer
    for left, right in limits:
        a, d = max(a, left), min(d, right)
    b, c = min(b, d), max(c, a)
    if a > b or c > d or _limit(b) < c:
        return None
    # Exclude dates that cannot be paired within four months, including month-end starts.
    earliest = max(a, c - timedelta(days=125))
    while _limit(earliest) < c:
        earliest += _DAY
    return dict(zip(_KEYS, [v.isoformat() for v in (earliest, b, c, min(d, _limit(b)))]))


def _span(a, b):
    return a if a == b else f'{a} 至 {b}'


def _describe(bounds):
    return ('开工 ' + _span(bounds['earliestStart'], bounds['latestStart']) +
            '，结束 ' + _span(bounds['earliestEnd'], bounds['latestEnd']))


def check(fields, context):
    """Return safe report lines, date projections and a separate finance guard."""
    country = context.get('country')
    if country is not None and (not isinstance(country, str) or not country.strip()):
        raise ValueError('country 须为本人或 Sponsor 确认的适用行名。')
    windows = context.get('windows', {})
    out = dict(status='unresolved', country=None, example=False, matches=[], bounds=None,
               block=False, lines=[], links=[dict(title='22 CFR 62.32(c) · 项目期限', url=_RULE)])
    lines = out['lines']
    try:
        if windows:
            calendar_check.compare(windows)
        if not isinstance(windows, dict):
            raise ValueError
        limits = [tuple(map(_date, pair)) for k, pair in windows.items() if k != 'offer']
        offer = _offer(fields, windows)
        changes = _changed(fields, windows)
    except (ValueError, TypeError, OverflowError):
        lines.append('岗位或个人日期不完整、顺序有误或两处记录冲突，先核对原件与跨年年份。涉及改期请取得书面更新。')
        return dict(out, block=True)

    season = windows.get('season')
    cross_season = season and season[0][:4] != season[1][:4]
    year = fields.get('year') or (offer and offer[0].year)
    if cross_season:
        year = _date(season[0]).year
        lines.append(f'按已提供的跨年窗口，以 {year} 为开窗年核对。')
    missing = [calendar_check.SOURCES[k] for k in ('break', 'program', 'onsite') if k not in windows]
    out['missing'] = missing
    if missing:
        lines.append('仍待核对' + '、'.join(missing) + '。')
    if limits:
        lines.append('已叠加' + '、'.join(calendar_check.SOURCES[k] + ' ' + _span(*v)
                                      for k, v in windows.items() if k != 'offer') + '。')
    if offer:
        out['bounds'] = _fit(offer, limits)
        if not out['bounds']:
            out.update(status='conflict', block=True)
            lines.append('原岗位起止与已知限制或四个月上限不相容。不能只截取其中几周当作可接受的合同。')
    else:
        lines.append('缺少岗位起止日或完整的开工、结束窗口，暂不能计算可选日期。')

    if changes:
        lines.append('、'.join(changes) + '。')
        reviewed = context.get('fields', {})
        if all(reviewed.get(k) and reviewed[k] == fields.get(k) for k in ('start', 'end')):
            lines.append('暂按人工复核的一对起止日演算，请保留书面改期文件并确认退押条件。')
        else:
            out.update(status='conflict', bounds=None, block=True)
            lines.append('请先取得书面更新，再按核实后的起止日测算。')

    program = windows.get('program')
    if program:
        if over_limit(*program):
            out.update(status='conflict', bounds=None, block=True)
            lines.append('所填 DS-2019 项目期超过四个日历月，请让 Sponsor 复核项目类别和起止日期。')
        for k in ('season', 'break'):
            if k in windows and not _contains(windows[k], program):
                out.update(status='conflict', bounds=None, block=True)
                lines.append(f"DS-2019 项目期超出{calendar_check.SOURCES[k]}。请先核实整段项目日期。")

    # An explicitly provided official season is also usable when no matching snapshot exists.
    if year != _TABLE['year'] or (not cross_season and offer and offer[0].year != year):
        lines.append('未能对应 2027 季内置表。请查该岗位适用年份的美国国务院原表，不跨季套用。')
    elif not country and 'season' in windows:
        lines.append('使用已核日期窗口。适用国别行仍需由 Sponsor 确认。')
    else:
        example = not country
        key = ' '.join((country or 'China').casefold().split())
        key = _ALIASES.get(key, key)
        rows = [r for r in _TABLE['rows'] if key in (x.casefold() for x in r[:3])]
        if rows:
            label, _, _, _, _, page = rows[0]
            out.update(country=None if example else label, example=example)
            if example:
                out['exampleCountry'] = label
                lines.append('适用国别未知。下列仅假设适用 China 行，不据语言推断，不改变个人预算。')
            elif 'season' in windows:
                lines.append('已核季别与内置表同时检查。如有新版或采用不同批次，须先与 Sponsor 核实。')
            lines.append(f"美国国务院 2027 季表第 {page} 页 · {_TABLE['updated']} 更新，{_TABLE['checked']} 核对。")
            out['links'].insert(0, dict(title=f'美国国务院 2027 季 · {label} · 第 {page} 页',
                                        url=_TABLE['source'] + f'#page={page}'))
            if len(rows) > 1 and 'season' in windows:
                chosen = [r for r in rows if windows['season'] ==
                          [f'{year}-{r[3]}', f'{year + int(r[3] > r[4])}-{r[4]}']]
                if chosen:
                    rows = chosen
                    lines.append('已按确认的完整国别窗口选择对应批次。')
            program_fits = not program or example
            for _, _, _, start, end, _ in rows:
                cross = start > end
                left = _date(f'{year}-{start}')
                right = _date(f'{year + int(cross)}-{end}')
                msg = f'{label} 行 {left} 至 {right}'
                if cross:
                    msg += '（按开窗年跨至次年推演，批次年份须经 Sponsor 核实）'
                valid_program = not program or _contains((str(left), str(right)), program)
                if not valid_program:
                    msg += '。DS-2019 项目期超出该行窗口'
                else:
                    program_fits = True
                if offer and not out['block'] and (valid_program or example):
                    fit = _fit(offer, limits + [(left, right)])
                    if fit:
                        out['matches'].append(dict(season=[str(left), str(right)], bounds=fit))
                        msg += '。结合已知限制，可选' + _describe(fit)
                    else:
                        msg += '。与岗位和已知限制无可配对的起止日'
                        gap=[]
                        if offer[1]<left:
                            gap.append(f'最晚开工日 {offer[1]} 比窗口开放早 {(left-offer[1]).days} 天')
                        if offer[2]>right:
                            gap.append(f'最早离岗日 {offer[2]} 比窗口截止晚 {(offer[2]-right).days} 天')
                        if gap:
                            msg+='。'+'，'.join(gap)
                            if len(rows)==1:
                                out['dateGap']=('若适用' if example else '按')+f' {label} 行，'+'，'.join(gap)+'。需先确认能否改期。'
                lines.append(msg + '。')
            if not program_fits:
                out.update(status='conflict', bounds=None, block=True)
            if not out['block'] and offer:
                if example:
                    out['status'] = 'example'
                    # No personal constraints: even a negative demonstration isn't a refusal.
                    if not limits:
                        out['bounds'] = None
                elif not out['matches']:
                    out.update(status='conflict', block=True, bounds=None)
                elif len(out['matches']) == 1:
                    out.update(status='match', bounds=out['matches'][0]['bounds'])
                else:
                    out.update(status='multiple', block=True, bounds=None)
                    lines.append('多组窗口相符，须确认本人适用哪一组后再计算整季收入，不能跨组拼接。')
        else:
            lines.append('未匹配 2027 原表行名。检查英文全名，未列地区请向 Sponsor 与美国国务院确认。')
            out['links'].insert(0, dict(title='美国国务院 2027 季日期表及未列地区说明', url=_TABLE['source']))

    if out['status'] == 'unresolved' and not limits:
        out['bounds'] = None
    if out['status'] == 'unresolved' and out['bounds'] and limits:
        lines.append('仅按已知限制，可选' + _describe(out['bounds']) + '。')
    if out['status'] == 'conflict':
        lines.insert(0, '日期有冲突，暂停个人整季测算。请联系 Sponsor 与雇主核实，必要时书面改期。此提示不判定个人资格。')
    lines.append('每组起止须单独核对。项目限于正式校假内且最长四个月，临界日由 Sponsor 核准。日期相容不代表获签或获准工作。')
    if offer and (out['block'] or out['matches'] or out['example'] or limits):
        lines.append('若退押金或补贴要求做到原定结束日，改期时请同步书面更新该日期和退款条件。')
    return out
