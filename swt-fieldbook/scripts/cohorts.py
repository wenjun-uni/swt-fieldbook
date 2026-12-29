#!/usr/bin/env python3
"""只读取指定的已授权、脱敏案例表。详见 references/cohorts.md。"""
import argparse
import csv
from decimal import Decimal
import json
from pathlib import Path
import re
import sys
import unicodedata

MINIMUM = 5
DIMS = ("state", "city", "store", "season", "role")
LABELS = ("同州", "同城", "同门店", "同季", "同岗")
METRICS = {
    "hours_week": ("每周实际工时（小时）", 168),
    "rent_week": ("每周个人住宿费（美元）", 100000),
    "commute_min": ("单程通勤（分钟）", 1440),
}
HEAD = {"kind", "authorized", "redacted", "person_id", "source_id",
        "status", *DIMS, *METRICS}
STATES = set(("AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA "
              "MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN "
              "TX UT VT VA WA WV WI WY DC PR GU VI AS MP").lower().split())
UNKNOWN = {"", "-", "none", "null", "unknown", "n/a", "na", "未定", "未知"}


def norm(s):
    return " ".join(unicodedata.normalize("NFKC", s).casefold().split())


def is_code(s):
    return s not in UNKNOWN and bool(re.fullmatch(r"[a-z][a-z0-9_-]{0,31}", s))


def dimensions(row):
    values = tuple(norm(row[k]) for k in DIMS)
    state, city, store, season, role = values
    if (state not in STATES or not is_code(store) or
            not re.fullmatch(r"[12][0-9]{3}-(spring|summer|fall|winter)", season)
            or any(x in UNKNOWN or len(x) > 80 for x in (city, role))):
        raise ValueError("核对州缩写、城市、门店代号、YYYY-summer 等季别和岗位")
    return values


def read_amount(s, key):
    if not s:
        return None
    if not re.fullmatch(r"[0-9]{1,6}(?:\.[0-9]{1,2})?", s) or Decimal(s) > METRICS[key][1]:
        raise ValueError("请核对 " + key + " 数值，缺失应留空")
    return Decimal(s)


def read_rows(stream, demo):
    reader = csv.DictReader(stream, strict=True)
    cols = reader.fieldnames or []
    if not cols:
        return []
    if set(cols) != HEAD or len(cols) != len(HEAD):
        raise ValueError("仅接受模板表头。请检查是否多列、少列或重名，不要附加个人信息")
    rows = []
    for item in reader:
        at = f"CSV 第 {reader.line_num} 行"
        if None in item or None in item.values():
            raise ValueError(at + "列数不正确")
        if norm(item["kind"]) != ("demo" if demo else "actual"):
            raise ValueError(at + "数据模式不符。虚构表须单独使用 --demo，禁止混入真实表")
        if not all(norm(item[k]) == "yes" for k in ("authorized", "redacted")):
            continue
        person, source = (norm(item[k]) for k in ("person_id", "source_id"))
        if not is_code(person) or not is_code(source):
            raise ValueError(at + "需有效匿名代号及原始来源代号")
        status = norm(item["status"])
        if status not in ("verified", "conflict", "unverified"):
            raise ValueError(at + "需标记 verified、conflict 或 unverified")
        if status == "conflict":
            rows.append((person, source, None, {}, status))
            continue
        try:
            target = dimensions(item)
            values = {k: read_amount(item[k].strip(), k) for k in METRICS}
        except ValueError as exc:
            raise ValueError(at + str(exc)) from None
        rows.append((person, source, target, values, status))
    return rows


def independent(rows):
    # 同一个人或同一原始来源都只算一组。连锁转载也要合并，不能只保留首行。
    links = {}
    def root(x):
        while x != links.setdefault(x, x):
            links[x] = links[links[x]]
            x = links[x]
        return x
    for person, source, *_ in rows:
        links[root("p:" + person)] = root("s:" + source)
    groups = {}
    for row in rows:
        groups.setdefault(root("p:" + row[0]), []).append(row)
    accepted = []
    conflict = False
    for group in groups.values():
        dims = {r[2] for r in group}
        mixed = any(len({r[3][k] for r in group if r[3].get(k) is not None}) > 1
                    for k in METRICS)
        if len(dims) != 1 or mixed or any(r[4] == "conflict" for r in group):
            conflict = True
            continue
        verified = [r for r in group if r[4] == "verified"]
        if not verified:
            continue
        combined = {k: next((r[3][k] for r in verified if r[3][k] is not None), None)
                    for k in METRICS}
        if any(v is not None for v in combined.values()):
            accepted.append((verified[0][2], combined))
    return accepted, conflict


def evaluate(stream, query, demo=False):
    target = dimensions(query)
    rows, conflict = independent(read_rows(stream, demo) if stream is not None else [])
    report = {
        "用途": "纯虚构演示，不得作为真实证据" if demo else "仅描述用户提供的已授权、脱敏记录",
        "限制": "不代表典型水平，不推算概率，不写入新岗位预算。须另核当季合同、班次和实际路线。",
        "逐层匹配": {},
        "观察区间": {},
        "待核实": [],
    }
    if conflict:
        report["资料提示"] = "文件中存在冲突，已剔除相关整组。请回到来源核实。"
    if not rows:
        report["结论"] = "没有可核对的授权案例，无法据此判断。"
        report["待核实"].append("能否取得同店、同季、同岗且经授权的实绩记录？")
        return report
    selected = rows
    for depth, label in enumerate(LABELS, start=1):
        selected = [(d, v) for d, v in selected if d[:depth] == target[:depth]]
        report["逐层匹配"][label] = bool(selected)
    if any(d[:3] == target[:3] and d[3] != target[3] for d, _ in rows):
        report["待核实"].append("同店其他季别仅供提问。新一季的客流、排班、住宿费和接驳有哪些变化？")
    if not selected:
        report["结论"] = "缺少完全匹配的案例，不合并不同地点、季别或岗位。"
        report["待核实"].append("请核实具体门店、季别、岗位职责和计薪方式能否一一对应。")
        return report
    hidden = []
    for key, (label, _) in METRICS.items():
        values = [v[key] for _, v in selected if v[key] is not None]
        if len(values) >= MINIMUM:
            report["观察区间"][label] = {
                "独立来源组数": len(values),
                "实际最小值": format(min(values), ".2f"),
                "实际最大值": format(max(values), ".2f"),
            }
        else:
            hidden.append(label)
    if hidden:
        report["未展示"] = {"原因": "该项缺失或独立来源不足，不展示样本统计", "指标": hidden}
        report["待核实"].append("有哪些同口径工时单、分摊账单或门到门计时记录可以补充？")
    report["结论"] = ("只展示相同条件下记录到的最小至最大值，极端值会影响两端。"
                    if report["观察区间"] else "证据不足，不报告数值。")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv_file", nargs="?", help="指定的 UTF-8 脱敏表")
    parser.add_argument("--demo", action="store_true", help="仅处理虚构练习数据")
    for key in DIMS:
        parser.add_argument("--" + key, required=True)
    args = parser.parse_args()
    try:
        if args.csv_file:
            with Path(args.csv_file).expanduser().open(encoding="utf-8-sig", newline="") as f:
                report = evaluate(f, vars(args), args.demo)
        else:
            report = evaluate(None, vars(args), args.demo)
        print(json.dumps(report, ensure_ascii=False, indent=2))
    except (OSError, csv.Error, ValueError) as exc:
        print("无法分析，请检查文件是否可读。" if isinstance(exc, (OSError, UnicodeError))
              else "输入错误。" + str(exc), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
