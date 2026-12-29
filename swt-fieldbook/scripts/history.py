"""离线比较公开招募季。联网只重查包内已审阅的原始链接。

重建历史索引须先按目录的字节 SHA-256 核对每份原文件（含异价版）。
PyMuPDF 2.2 逐页 page.get_text()，以 ' '.join(normalize('NFKC', text).split())
规范化，记录 UTF-8 的 SHA-256 十六进制，空页记 null。不留原文。
只摘录唯一、明确标注 Estimated weekly wages including tips 的美元金额与页码。
网页、其他费项、模糊范围和缺失值都不反推。
"""
from decimal import Decimal
from http.client import HTTPException
import json
import math
import re
from threading import Thread
import time

import employers

INDEX = employers.CATALOGUE.with_name('historical_checks.json')
LIMIT = 8
WAIT_SECONDS = 15


def _pages(item, index):
    entry = index.get(item['sha256'])
    pages = entry.get('pages') if isinstance(entry, dict) else None
    if (isinstance(pages, list) and len(pages) == entry.get('count')
            and all(isinstance(v, str) and re.fullmatch('[0-9a-f]{64}', v) for v in pages)):
        return tuple(pages)
    return ()


def _difference(a, b):
    if not (a and b):
        return '网页、缺指纹或含无可提取文字的页，无法完整对照正文'
    if a == b:
        return f'共 {len(a)} 页，逐页提取文字相同，疑似沿用，不能当独立样本'
    different = [str(i) for i, (x, y) in enumerate(zip(a, b), 1) if x != y]
    note = '页数从 %d 变为 %d。' % (len(a), len(b)) if len(a) != len(b) else ''
    if different:
        note += '按页码比对，文字有变化的页为 ' + '、'.join(different)
    return note


def _weekly(item, index):
    entry = index.get(item['sha256'])
    value = entry.get('weekly') if isinstance(entry, dict) else None
    if not isinstance(value, dict):
        return None
    amount, page = value.get('amount'), value.get('page')
    if (type(amount) in (int, float) and math.isfinite(amount) and amount >= 0
            and type(page) is int and type(entry.get('count')) is int and 1 <= page <= entry['count']):
        return {'amount': amount, 'page': page}
    return None


def _weekly_note(row, value):
    if row['hours'] is None or row['rate'] is None:
        return '缺少同表单一平均工时或时薪，不反推。'
    listed = Decimal(str(value['amount']))
    base = Decimal(str(row['rate'])) * Decimal(str(row['hours']))
    delta = listed - base
    if not delta:
        return ''
    reason = ('同表列无小费资格。' if row.get('tips') is False
              else '含小费估值与基础工资口径可能不同，差额不能当作小费。')
    return (f"{row['year']} 主表 p.{value['page']} 含小费预计周薪 ${listed:.2f}，"
            f"同表时薪 ${row['rate']:g} × 预计平均 {row['hours']:g} 小时 = ${base:.2f}，"
            f"表列比乘积{'高' if delta > 0 else '低'} ${abs(delta):.2f}。"
            + reason + '请核实计算依据，不据此推断实发。')


def _summary(rows, index, weekly):
    notes = []
    if len(rows) == 1:
        notes.append('目录仅一季，没有跨季趋势依据。')
    elif all(r.get('addressConfirmed') for r in rows):
        notes.append('已按场所地址归组，仍需核对本人工作地点和职责。')
    elif all(r.get('mapMatched') for r in rows):
        notes.append('按地图线索归组，须核准地址和岗位。')
    else:
        notes.append('仅为同城同名或别名匹配，须先确认同一场所和岗位。')

    seen = {}
    last = None
    for row in rows:
        year = row['year']
        pages = _pages(row, index)
        if row['id'] in weekly:
            issue = _weekly_note(row, weekly[row['id']])
            if issue:
                notes.append(issue)
        if last:
            prev = _pages(last, index)
            changes = []
            for key, title in [('rate', '时薪($)'), ('hours', '周工时'),
                               ('hoursLow', '低档工时'), ('hoursHigh', '高档工时'),
                               ('previousHours', '各表填报的上年周均工时')]:
                if last[key] != row[key]:
                    values = ['未列' if r[key] is None else f'{r[key]:g}' for r in [last, row]]
                    changes.append(title + ' ' + '→'.join(values))
            if (last['rent'], last['rentBasis']) != (row['rent'], row['rentBasis']):
                changes.append('住宿金额或口径有变，逐季核实')
            if row['hoursBasis'] != last['hoursBasis']:
                changes.append('工时口径有变化，不宜直接比较')
            if row.get('tips') != last.get('tips'):
                changes.append('小费说明有变化，须另查分配规则')
            if year - last['year'] > 1:
                notes.append(f"{last['year']} 至 {year} 之间有招募季缺档，不能推断连续趋势。")
            notes.append(f"{last['year']}→{year} " + ('，'.join(changes) or '表列时薪、工时和住宿口径未变')
                         + '。' + _difference(prev, pages))
            if pages in seen and pages != prev:
                notes.append(f'{year} 与 {seen[pages]} 逐页提取文字相同，不重复计入独立样本。')
        if pages:
            seen.setdefault(pages, year)
        alt = row.get('alternate')
        if alt:
            other = _weekly(alt, index)
            pay = (f"另一版 p.{other['page']} 含小费预计周薪 ${other['amount']:.2f}，不可与主表交叉计算。"
                   if other else '')
            notes.append(f"{year} 同季异价，主表 ${row['rate']:g}/时，另一版 ${alt['rate']:g}/时。"
                         + pay + '请书面核实时薪，勿取高值或平均。' + _difference(pages, _pages(alt, index)))
        last = row
    return notes


def _check(rows, notes):
    # Reload the trusted catalogue. Never request a passed-in URL or send user fields.
    packed = json.loads(employers.CATALOGUE.read_text(encoding='utf-8'))
    employers.validate(packed)
    approved = {x['id']: x for x in packed}
    requests = {}
    for item in rows:
        src = approved.get(item['id'])
        if src != item:
            notes.append('包外或不一致的来源已跳过。')
            continue
        requests[src['url']] = src
        if src.get('alternate'):
            requests[src['alternate']['url']] = src['alternate']
    if len(requests) > LIMIT:
        notes.append(f'仅复核前 {LIMIT} 份，其他为离线记录。')
    pending = list(requests.values())[:LIMIT]
    results = {}

    def fetch(src):
        try:
            results[src['url']] = employers.recheck(src)
        except (HTTPException, OSError, ValueError):
            results[src['url']] = '未能读取原始来源，请人工复核'

    deadline = time.monotonic() + WAIT_SECONDS
    workers = [Thread(target=fetch, args=(src,), daemon=True) for src in pending]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join(max(0, deadline - time.monotonic()))
    checks = [{'url': x['url'], 'status': results.get(x['url'], '超时或失败，未复核')} for x in pending]
    if any(x['status'] != 'PDF 与核对版本相同' for x in checks):
        notes.append('变动、失败或超时的来源暂停引用。网页响应不能证明内容相同，须人工核对。')
    return checks


def compare(hits, catalogue, online=False):
    """Expand each selected role to its full local series. Preserve original rows and source qualifiers."""
    hits = list(hits)
    series = {employers.series_key(row): [] for row in hits}
    if not series:
        return {'groups': [], 'checks': [], 'notes': ['内置目录未命中同岗记录。另查的资料单独列出，缺少存档不能据此评价雇主。']}
    for row in catalogue:
        key = employers.series_key(row)
        if key in series:
            series[key].append(row)
    notes = ['公开招募条件不代表实际发薪或保证工时。上年均值是资料方填报，可能沿用，不得直接用于预算。',
             '按页比较规范化提取文字，无法覆盖图片和签章。换页也会造成差异，需查原文。']
    try:
        raw = json.loads(INDEX.read_text(encoding='utf-8'))
        if not isinstance(raw, dict) or raw.get('schema') != 1 or not isinstance(raw.get('pdfs'), dict):
            raise ValueError('invalid index')
        index = raw['pdfs']
    except (OSError, ValueError):
        notes.append('正文索引缺失或无效，仅对照目录字段。请重新安装完整包。')
        index = {}
    groups = []
    for rows in series.values():
        if rows:
            rows.sort(key=lambda r: r['year'])
            weekly = {r['id']: value for r in rows if (value := _weekly(r, index)) is not None}
            groups.append({'rows': rows, 'notes': _summary(rows, index, weekly), 'weekly': weekly})
    checks = []
    if online is True and groups:
        selected = {row['id'] for row in hits}
        ordered = sorted((row for group in groups for row in group['rows']),
                         key=lambda r: (r['id'] not in selected, -r['year']))
        checks = _check(ordered, notes)
    else:
        notes.append('离线目录，未实时复核来源。')
    return {'groups': groups, 'checks': checks, 'notes': notes}
