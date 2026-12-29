"""Keep separately labelled seasonal accommodation options from leaking into one another."""
import re

OPTIONS = re.compile(r'(?im)^[ \t]*(?:accom{1,2}odation|housing) option\s*:[^\f\n]{0,150}')
TAG = re.compile(r'(?i)\b(summer|winter|spring|fall|autumn)\b[ -]+(20\d\d)\b')
END = re.compile(r'(?im)^[ \t]*gender restrictions?\s*:[^\f\n]*')


def scope(file, pages, fields):
    """Only remove unambiguous, complete, out-of-season housing *blocks*.

    Many PDF forms emit bottom labels before the values above them. Use physical
    order on the housing pages only, preserving all original page separators.
    """
    headers = [i for i,t in enumerate(pages) if OPTIONS.search(t)]
    if not headers or len({m[0].lower() for i in headers for m in TAG.finditer(pages[i])
                          if any(m[0] in head[0] for head in OPTIONS.finditer(pages[i]))})<2:
        return None
    fallback = dict(pages=[i+1 for i in headers], filtered=False,
                    message='住房栏出现多个季节，版面边界不清。须逐页核对，不能合并不同批次的租金、退押、班车和接机承诺。')
    first=headers[0]
    selected=fields.get('start') or fields.get('earliestStart')
    latest=fields.get('start') or fields.get('latestStart') or selected
    if not selected or not latest or selected[:4]!=latest[:4]:
        return fallback
    copy=list(pages)
    if file.suffix.lower()=='.pdf':
        try:
            import pymupdf
            with pymupdf.open(str(file)) as pdf:
                for i in range(first,min(len(pages),headers[-1]+2)):
                    copy[i]=pdf[i].get_text(sort=True)
        except (ImportError,RuntimeError,ValueError,OSError,IndexError,TypeError):
            return fallback
    body='\f'.join(copy)
    groups=list(OPTIONS.finditer(body))
    tags=[TAG.search(m[0]) for m in groups]
    if len(tags)<2 or not all(tags):
        return fallback
    # Resolve by a unique year and compatible season only. Never guess the official batch.
    def matches(m):
        if m[2]!=selected[:4]:
            return False
        months={'summer':(5,9),'winter':(1,3),'spring':(3,5),'fall':(9,11),'autumn':(9,11)}
        lo,hi=months[m[1].lower()]
        a,b=int(selected[5:7]),int(latest[5:7])
        return lo<=a<=b<=hi or m[1].lower()=='winter' and 11<=a<=b<=12
    hits=[i for i,t in enumerate(tags) if matches(t)]
    if len(hits)!=1:
        return fallback
    blocks=[]
    pos=0
    excluded=[]
    for i,m in enumerate(groups):
        stop=groups[i+1].start() if i+1<len(groups) else len(body)
        closing=END.search(body,m.end(),stop)
        if not closing or not re.search(r'(?i)estimated weekly cost|weekly rent|rent per week',body[m.end():closing.end()]):
            return fallback
        if i==hits[0]:
            continue
        segment=body[m.start():closing.end()]
        label=tags[i][0]
        if re.search(r'(?i)(?:airport|pick[ -]?up).{0,48}(?:24/7|24 hours)',segment):
            label+='（含全天接机说明）'
        excluded.append(label)
        blocks.extend([body[pos:m.start()], '\f'*segment.count('\f')])
        pos=closing.end()
    scoped=''.join(blocks)+body[pos:]
    if scoped.count('\f')!=len(pages)-1:
        return fallback
    return dict(pages=fallback['pages'],filtered=True, text=scoped,
                message='按开工窗口暂选 '+tags[hits[0]][0]+' 的住房栏，另列的 '+'、'.join(excluded)+
                        ' 未计入。请按原件版面、个人批次和最终房号确认住宿、接机与退房条件。')
