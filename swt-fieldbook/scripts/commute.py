"""Check a shift end against the last usable departure, in local time."""
import argparse, json, re
from datetime import datetime

def local_time(s):
    if not re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d",s):
        raise ValueError("请提供当地日期和时间，如 2027-07-01 23:55")
    return datetime.strptime(s,"%Y-%m-%d %H:%M")

def check(end, last, close, walk, buffer, late):
    if not all(type(v) == int and 0<=v<=720 for v in [close,walk,buffer,late]):
        raise ValueError("分钟数限 0–720 的整数")
    diff=int((local_time(last)-local_time(end)).total_seconds()/60)
    if not -1440<diff<1440:
        raise ValueError("请核对跨午夜的日期与班次")
    margin=diff-close-walk-buffer
    def grade(minutes):
        if minutes < 0: return "到站时已过计划发车时间"
        if minutes == 0: return "到站恰逢发车，不能保证赶上"
        if minutes < buffer: return "仍在发车前，未达到提前候车目标"
        return "达到提前候车目标"
    reach = diff-close-walk
    return {"正常距发车_分钟":reach,"延时距发车_分钟":reach-late,
            "正常扣除缓冲后_分钟":margin,"延时扣除缓冲后_分钟":margin-late,
            "保持候车目标最多可多留_分钟":margin if margin>=0 else None,
            "正常判断":grade(reach),"延时判断":grade(reach-late),
            "边界":"只做同一当地时区的时刻差。另核运营日期、方向、换乘、特殊日与实际步行条件。"}
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for x in ["end","last"]:p.add_argument("--"+x,required=True)
    for x in ["close","walk","buffer","late"]:p.add_argument("--"+x,type=int,required=True)
    try: print(json.dumps(check(**vars(p.parse_args())),ensure_ascii=False,indent=2))
    except ValueError as e:p.error(str(e))
