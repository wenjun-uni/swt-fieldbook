"""Private, local, source-attributed SWT journal. Only reviewed summaries can leave it."""
import argparse
import datetime as dt
import json
from pathlib import Path
import re
import sqlite3
import sys
import unicodedata
from contextlib import closing

ROOT = Path(__file__).resolve().parent.parent
KINDS = ("回忆", "约定", "排班", "实绩", "他述", "反思", "官方")
REQUIRED = set("id case year when topic kind text source".split())
OPTIONAL = {"place", "review_by", "replaces"}
SENSITIVE = re.compile(r"@|https?://|www\.|[\\/]|(?:\d[\s.()\-]*){7}|[A-Za-z]{1,3}\d{6,}|(?:微信|QQ|电话|邮箱|护照|SSN|微信号|手机号|门牌|学号|SEVIS ID)\s*[:：号为是=]?\s*[a-zA-Z0-9_\-]{3,}", re.I)
ALIASES = ["住宿 房租 住房 rent housing", "排班 工时 工资单 hours shift paystub", "通勤 末班车 班车 公交 shuttle bus", "面试 面签 interview", "押金 退款 deposit refund"]
def require(ok, why):
    if not ok:
        raise ValueError(why)

def external(path):
    path = Path(path).expanduser().resolve()
    require(ROOT not in path.parents and ROOT != path, "请把个人记录和审核稿放在安装包以外。")
    return path

def load(path):
    if path == "-":
        return json.load(sys.stdin)
    return json.loads(Path(path).expanduser().read_text(encoding="utf-8-sig"))

def validate(row):
    require(isinstance(row, dict) and REQUIRED <= set(row) <= REQUIRED|OPTIONAL, "字段不完整或包含未知字段，见 journal.md。")
    for field, value in row.items():
        if field == "year":
            require(type(value) is int and 1900<=value<=2100, "year 须为四位事件年份。")
        else:
            require(isinstance(value,str) and value.strip() and len(value)<=1300, field+" 应为非空短文本。")
    for key in ("id", "case", "replaces"):
        if key in row:
            require(re.fullmatch(r"[a-zA-Z0-9_-]{1,60}",row[key]), key+" 仅限数字、字母、短横线及下划线。")
    require(row["kind"] in KINDS, "来源类型错误。")
    if row["kind"] == "官方":
        require("review_by" in row, "官方摘记需附下次复核日期。")
    if "review_by" in row:
        require(dt.date.fromisoformat(row["review_by"]).isoformat()==row["review_by"], "复核日期须为 YYYY-MM-DD。")
    for field in ["text","place","source","topic","when"]:
        require(not SENSITIVE.search(norm(row.get(field,""))), "请删去可识别信息、文件路径或链接，使用不含身份信息的来源标签。")

def add(db, batch):
    if isinstance(batch,dict):
        batch = [batch]
    require(isinstance(batch,list) and batch, "需要一条或一组记录。")
    count = 0
    with db:
        for row in batch:
            validate(row)
            s = json.dumps(row, ensure_ascii=False,sort_keys=True)
            current = db.execute("select payload from events where id=?",(row["id"],)).fetchone()
            if current:
                require(current[0]==s, "已有同名记录。更正时请使用新 ID 和 replaces。")
                continue
            old = row.get("replaces")
            if old:
                orig = db.execute("select payload from events where id=? and id not in (select prior from events where prior is not null)",(old,)).fetchone()
                require(orig and json.loads(orig[0])["case"] == row["case"], "更正对象必须是同一事件的当前记录。")
            db.execute("insert into events values(?,?,?)",(row["id"],s,old))
            count += 1
    return {"新增":count,"重复跳过":len(batch)-count}

def norm(s):
    return unicodedata.normalize("NFKC",s).casefold()
def find(db, args):
    allrows = [json.loads(v) for v, in db.execute("select payload from events order by rowid")]
    superseded = {r.get("replaces") for r in allrows}
    terms = norm(args.query).split()
    today = dt.date.today().isoformat()
    hits, cases = [],set()
    for r in allrows:
        if r["id"] in superseded and not args.history: continue
        if args.case and r["case"]!=args.case: continue
        if args.year and r["year"]!=args.year: continue
        fields = norm(" ".join(map(str,r.values())))
        if any(not any(s in fields for s in [term]+[w for g in ALIASES if term in g.split() for w in g.split()]) for term in terms): continue
        flags=[]
        if r["id"] in superseded: flags.append("已被更正")
        if r.get("review_by","9999-12-31")<=today: flags.append("到期需复核")
        hits.append(dict(r,flags=flags))
        cases.add(r["case"])
    return {"记录数":len(hits),"事件数":len(cases),"记录":hits}

def draft(db, items, dest):
    require(isinstance(items,list) and items,"请选定具体记录并另写公开摘要。")
    output=[]
    seen=set()
    for item in items:
        require(type(item) is dict and set(item)=={"id","summary","question","approved"} and item["approved"] is True,"仅能导出每项都确认过的摘要和问题。")
        key=item["id"]
        require(isinstance(key,str) and key not in seen,"ID 重复或无效。")
        seen.add(key)
        raw=db.execute("select payload from events where id=? and id not in (select prior from events where prior is not null)",(key,)).fetchone()
        require(raw,"找不到记录或该记录已被更正。")
        r=json.loads(raw[0])
        require(r["kind"] not in ("他述","官方"), "不自动导出他述与政策摘记。")
        for k in ["summary","question"]:
            value=item[k]
            require(isinstance(value,str) and 0<len(value.strip())<=320 and "\n" not in value and not SENSITIVE.search(norm(value)) and not re.search(r"[<>\[\]`]",value), "请重新检查拟公开文本和可能的身份线索。")
            require(norm(r["text"].strip()) not in norm(value) and norm(r["source"].strip()) not in norm(value),"请另写可公开的概述，去掉原始出处。")
        output.append({"编号":"C%02d"%(len(output)+1),"年份":r["year"],"依据":r["kind"],"概要":item["summary"],"读者可追问":item["question"]})
    with external(dest).open("x",encoding="utf-8") as f:
        json.dump({"用途":"本地复核稿，未发布。请人工复核组合识别风险和授权。","案例":output},f,ensure_ascii=False,indent=2)
    return {"待复核":len(output),"已发布":False}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--book",required=True,help="包外私有 .sqlite 文件")
    subs=p.add_subparsers(dest="mode",required=True)
    a=subs.add_parser("add");a.add_argument("input")
    a=subs.add_parser("find");a.add_argument("query",nargs="?",default="");a.add_argument("--case");a.add_argument("--year",type=int);a.add_argument("--history",action="store_true")
    a=subs.add_parser("draft");a.add_argument("approval");a.add_argument("out")
    a=subs.add_parser("forget");a.add_argument("case");a.add_argument("--confirm-case",required=True)
    args=p.parse_args()
    path=external(args.book)
    require(path.suffix==".sqlite","请用独立的 .sqlite 文件。")
    if args.mode=="add" and not path.exists():
        path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        path.touch(mode=0o600,exist_ok=False)
    if not path.is_file() and args.mode=="find":
        return {"事件数":0,"记录":[],"提示":"尚未建立手记"}
    require(path.is_file(),"未找到指定手记。")
    with closing(sqlite3.connect(path.as_uri()+("?mode=ro" if args.mode in ("draft","find") else "?mode=rw"),uri=True)) as db:
        if args.mode=="add":
            db.execute("create table if not exists events (id text primary key,payload text not null,prior text unique)")
            return add(db,load(args.input))
        if args.mode=="find":return find(db,args)
        if args.mode=="draft":return draft(db,load(args.approval),args.out)
        require(args.case==args.confirm_case,"两个事件代号必须一致。")
        ids=[(k,) for k,v in db.execute("select id,payload from events") if json.loads(v)["case"]==args.case]
        with db:
            db.executemany("delete from events where id=?",ids)
        return {"删除事件记录数":len(ids)}

if __name__=="__main__":
    try:
        print(json.dumps(main(),ensure_ascii=False,indent=2))
    except (ValueError,OSError,sqlite3.Error) as e:
        print("未完成。"+str(e),file=sys.stderr)
        sys.exit(2)
