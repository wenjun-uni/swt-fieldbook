"""Intersect stated dates. A planning aid only, not a determination of eligibility."""
import json
import sys
from datetime import datetime
from pathlib import Path

SOURCES={"season":"当季适用日期表","break":"正式校假","program":"DS-2019 项目期","offer":"岗位期间","onsite":"本人可在岗日期"}
def compare(obj):
    if not isinstance(obj,dict) or not obj or set(obj)-set(SOURCES):
        raise ValueError("需要至少一个已知时间段。允许的键为 "+", ".join(SOURCES))
    dates={}
    for key, pair in obj.items():
        if not isinstance(pair,list) or len(pair)!=2 or not all(isinstance(x,str) for x in pair):
            raise ValueError(key+" 需要起止日数组")
        start, end=(datetime.strptime(x,"%Y-%m-%d").date() for x in pair)
        if [start.isoformat(), end.isoformat()]!=pair:raise ValueError(key+" 需按 YYYY-MM-DD 填写日期")
        if start>end:raise ValueError(key+" 开始晚于结束，请核对跨年")
        dates[key]=(start,end)
    left=max(d[0] for d in dates.values())
    right=min(d[1] for d in dates.values())
    missing=[label for k,label in SOURCES.items() if k not in dates]
    result={"待确认":missing,"最晚开始约束":[SOURCES[k] for k,v in dates.items() if v[0]==left],
            "最早结束约束":[SOURCES[k] for k,v in dates.items() if v[1]==right],
            "日历交集":[left.isoformat(),right.isoformat()] if left<=right else None,
            "交集日历天数":max(0,1+(right-left).days),
            "说明":"按含首尾日的日历交集。须另查四个月限制、资格、规定与 Sponsor 审核，不是工作许可或保证班次。"}
    if "offer" in dates:
        a,b=dates["offer"]
        result["岗位范围内未覆盖的日历天数"]=(b-a).days+1-result["交集日历天数"]
    return result
if __name__=="__main__":
    try:
        if len(sys.argv)!=2: raise ValueError("用法 python3 scripts/calendar_check.py 输入.json")
        print(json.dumps(compare(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig"))),ensure_ascii=False,indent=2))
    except (OSError,ValueError) as e:
        sys.exit("未完成。"+str(e))
