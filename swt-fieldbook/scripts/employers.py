"""查询已审阅的公开招聘资料。默认离线，绝不下载或读取个人手记。"""
import argparse
from datetime import date
import hashlib
import json
import math
from pathlib import Path
import re
import ssl
from urllib import parse, request
from urllib.error import URLError

DIRECTORY = Path(__file__).resolve().parent
CATALOGUE = DIRECTORY.parent / "references" / "employers.json"
if not CATALOGUE.exists():
    CATALOGUE = DIRECTORY / "employers.json"
HOSTS = frozenset({"www.ihappyeducation.com","www.acadexthailand.com","stany.pl", "www.speedwing.org", "cdn.unitedtowers.com",
                   "orange-bg.fra1.cdn.digitaloceanspaces.com", "ieo-worktravel.com"})


def validate(items):
    """Require field-level attribution. Prohibit actual personal records here."""
    if not isinstance(items, list) or not items:
        raise ValueError("空目录")
    ids, sources, hashes = set(), set(), set()
    for row in items:
        id_ = row["id"]
        if not id_ or id_ in ids or row["url"] in sources:
            raise ValueError("重复的职位编号或来源 " + id_)
        ids.add(id_)
        sources.add(row["url"])
        if row["kind"] != "offer":
            raise ValueError("此表只收公开招募 " + id_)
        for key in ("state", "employer", "role", "city", "source", "hoursBasis",
                    "rentBasis", "yearBasis", "pages", "notes"):
            if not isinstance(row[key], str) or not row[key].strip():
                raise ValueError(f"{id_} 缺少 {key}")
        date.fromisoformat(row["checked"])
        url = parse.urlsplit(row["url"])
        if url.scheme != "https" or url.netloc not in HOSTS or url.query or url.fragment:
            raise ValueError("请先人工审阅来源域名和链接 " + id_)
        if url.path.endswith(".pdf") and not re.fullmatch("[a-f0-9]{64}", row["sha256"] or ""):
            raise ValueError("缺少 PDF 摘要 " + id_)
        if row["sha256"]:
            if row["sha256"] in hashes:
                raise ValueError("重复文档 " + id_)
            hashes.add(row["sha256"])
        if row.get("alternate"):
            alt=row["alternate"]
            alturl=parse.urlsplit(alt["url"])
            if (alturl.scheme!="https" or alturl.netloc not in HOSTS or alturl.query or alturl.fragment
                    or not re.fullmatch("[a-f0-9]{64}",alt["sha256"]) or alt["url"] in sources
                    or alt["sha256"] in hashes or not alt["pages"]):
                raise ValueError("异价来源有误 "+id_)
            sources.add(alt["url"])
            hashes.add(alt["sha256"])
        if type(row["year"]) != int or not 2000 <= row["year"] <= 2100:
            raise ValueError("年份格式错误 " + id_)
        for key in ("hours", "hoursLow", "hoursHigh", "previousHours", "rent", "rate"):
            n = row[key]
            if n is None:
                continue
            if type(n) not in (int, float) or not math.isfinite(n) or n < 0:
                raise ValueError(f"{id_} {key} 无效")
            if "hours" in key.lower() and n > 168:
                raise ValueError(f"{id_} 工时超界")
        hs = [row[k] for k in ("hoursLow", "hours", "hoursHigh") if row[k] is not None]
        if not hs or hs != sorted(hs):
            raise ValueError("工时口径不一致 " + id_)
        if row["previousHours"] is not None:
            if row["previousYear"] != row["year"] - 1 or not row["previousBasis"]:
                raise ValueError("上年数据缺少年份或限制 " + id_)
        elif row["previousBasis"] or row["previousYear"]:
            raise ValueError("上年空值不得补全 " + id_)


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def recheck(row):
    """Do not follow changed URLs. Check content in memory, never update a fact automatically."""
    try:
        context = ssl.create_default_context()
        paths = ssl.get_default_verify_paths()
        if not (paths.cafile or paths.capath) and Path("/etc/ssl/cert.pem").is_file():
            context.load_verify_locations("/etc/ssl/cert.pem")
        opener = request.build_opener(NoRedirect, request.HTTPSHandler(context=context))
        public_record = request.Request(row["url"], headers={"User-Agent":"SWT-Fieldbook/10.0 (public source verification)"})
        with opener.open(public_record, timeout=12) as page:
            if row["sha256"] is None:
                return "网页响应正常，仍须人工核准内容和日期"
            limit = 8 * 1024 * 1024
            data = page.read(limit + 1)
            if len(data) > limit or not data.startswith(b"%PDF"):
                return "文档格式或大小发生变化，暂停引用"
            return ("PDF 与核对版本相同" if hashlib.sha256(data).hexdigest() == row["sha256"]
                    else "PDF 已变动，暂停引用并复核")
    except (URLError, TimeoutError, OSError) as error:
        return "自动查阅失败，人工核对 " + type(error).__name__


def select(items, args):
    def norm(s):
        return " ".join(s.casefold().split())
    result = []
    for r in items:
        if (args.state and norm(args.state) != norm(r["state"])
                or args.city and norm(args.city) != norm(r["city"])
                or args.year and args.year != r["year"]
                or args.employer and norm(args.employer) not in norm(r["employer"])
                or args.role and norm(args.role) not in norm(r["role"])):
            continue
        if args.recheck:
            r = dict(r, linkCheck=recheck(r))
            if r.get('alternate'):
                r['alternateCheck']=recheck(r['alternate'])
        result.append(r)
    return result


def series_key(r):
    return (r['state'],r['city'].casefold(),r['season'],r.get('siteKey',r['employer']).casefold(),
            r.get('roleKey',r['role']).casefold())


def timelines(items,hits):
    """Show comparable published terms, even when the query picked a single season."""
    keys={series_key(r) for r in hits}
    groups={}
    for item in items:
        key=series_key(item)
        if key in keys:
            groups.setdefault(key,[]).append(item)
    fields=('year','employer','role','city','state','rate','hours','hoursLow','hoursHigh','rent','rentBasis',
            'hoursBasis','tips','yearBasis','url','pages','notes','alternate','mapMatched','addressConfirmed')
    return [[{k:i[k] for k in fields if k in i} for i in sorted(g,key=lambda x:x['year'])]
            for g in groups.values() if len({x['year'] for x in g})>1]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--state", help="工作州缩写")
    p.add_argument("--city", help="完整英文城镇名")
    p.add_argument("--year", type=int, help="招募季年份")
    p.add_argument("--employer", help="英文门店名片段")
    p.add_argument("--role", help="英文岗位名片段")
    p.add_argument("--recheck", action="store_true", help="仅联网请求命中条目的公开来源并对比 PDF，绝不自动修改本机档案")
    p.add_argument("--check", action="store_true", help="只做离线目录一致性检查")
    args = p.parse_args()
    items = json.loads(CATALOGUE.read_text(encoding="utf-8"))
    validate(items)
    if args.check:
        print("目录检查通过", len(items))
        return
    rows = select(items, args)
    print(json.dumps({
        "范围": "指定来源的公开岗位资料，不代表雇主表现或可获工时。上年平均填报值仅作追问线索。",
        "结果": rows, "跨年招聘对照（按同城场所和岗位匹配）":timelines(items,rows),
        "提示": "请核实门店地址、季别和具体职责，不自动写入预算。" if rows
                else "没有匹配的公开记录。无法据此评价雇主。核实英文别名、分店、岗位和年份。"
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
