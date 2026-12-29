"""A view of an existing design grouped by the parts a user can name.

Groups reference the original parameter IDs. They do not change editable values,
constraints, the feature history or the model used for verification.
"""
from collections import Counter, defaultdict
import re

WHOLE = '整体'
TOKEN = re.compile(r'[a-zA-Z][a-zA-Z0-9_]*')
OVERVIEW = re.compile(r'(整体|总[体成]?|全局|主要|外形|基础|总体外形|通用|常用|外部|全局外形)?(控制|尺寸|参数|大小|规格|外形|概览)?$')


def section(text):
    name = re.split(r'[/／>·｜|：:]', text or '', 1)[0].strip()
    if OVERVIEW.fullmatch(name):
        return WHOLE
    return re.sub(r'(?<=..)(?:尺寸|参数)$', '', name).strip()[:24]


def stem(key):
    prefix, sep, _ = key.lower().partition('_')
    if sep and prefix not in ('left','right','front','rear','top','bottom','outer','inner','min','max'):
        return prefix
    return ''


def legacy(params, direct, main):
    """Old files lack area tags. Prefer shared product labels over construction steps."""
    names = {}
    remaining = [p for p in params if p['id'] not in main]
    heads = Counter(p['label'][:2] for p in params if len(p['label'])>2)
    for p in remaining:
        k, label = p['id'], p['label']
        if '孔' in label and not re.search('孔板|孔座',label):
            names[k] = '孔位'
        elif heads[label[:2]]>1 and not re.match('整体|外形|中心|两侧|底部|顶部|左右|前后|横向|纵向',label):
            names[k] = label[:2]
    # A less obvious control can belong to a named group when the same
    # construction is the only one referring to it.
    for p in remaining:
        k = p['id']
        if k in names or not direct[k]:
            continue
        related = {name for q,name in names.items() if direct[k] <= direct[q]}
        if len(related)==1:
            names[k] = related.pop()
    # Fold positional variants only if a broader family already controls
    # the same construction. Keep separate left/right-only components apart.
    for p in remaining:
        key,label=p['id'],p['label']
        if key not in names and len(label)>=2 and label[0] in '前后上下左右':
            siblings={n for n in names.values() if n.endswith(label[1]) and n[0] not in '前后上下左右'}
            if len(siblings)==1:
                family=siblings.pop()
                if direct[key] and any(n==family and direct[key]<=direct[k] for k,n in names.items()):
                    names[key]=family
    for label in sorted(set(names.values())):
        if len(label)<2 or label[0] not in '前后上下左右':
            continue
        targets = {n for n in names.values() if n[0] not in '前后上下左右' and n.endswith(label[1:])}
        if len(targets)==1:
            broader = targets.pop()
            nodes = set().union(*(direct[k] for k,n in names.items() if n==broader))
            for k,n in names.items():
                if n==label and direct[k] and direct[k]<=nodes:
                    names[k]=broader
    return names


def merge_sections(groups, direct):
    """Collapse detail headings that demonstrably belong to a larger part."""
    # A repeated feature can have separate sizes for its centre and ends.
    # A shared layout, when present, is the parent of those small controls.
    for layout in list(groups):
        root=re.sub(r'(布局|阵列|排列|分布)$','',layout)
        if len(root)<2 or root==layout or layout not in groups:
            continue
        family=[name for name in groups if name in (root,layout) or (len(groups[name])<=2 and
                re.sub(r'^(左侧|右侧|两侧|左右|中间|中央|前侧|后侧|上下|前后)','',name)==root)]
        if len(family)<2:
            continue
        rows=[k for name in family for k in groups.pop(name)]
        nodes=set().union(*(direct[k] for k in rows))
        for name in list(groups):
            if name.startswith(root[-1]) and len(groups[name])==1 and direct[groups[name][0]] and direct[groups[name][0]]<=nodes:
                rows.extend(groups.pop(name))
        groups[root]=rows
    # Two locally named details can be sections of one profile even if the
    # earlier design did not include its parent as an area.
    for name in list(groups):
        if name not in groups or len(name)<4 or len(groups[name])>2:
            continue
        for other in list(groups):
            if other==name or other[:2]!=name[:2] or len(groups[other])>2:
                continue
            a,b = (set().union(*(direct[k] for k in groups[n])) for n in (name,other))
            if len(a&b)>=2 and len(a&b)>=.75*min(len(a),len(b)) and 2*len(a&b)>=len(a|b):
                root=name[:2]
                if root not in groups and root not in ('左侧','右侧','前部','底部','安装','侧面','内部','外部'):
                    groups[root]=groups.pop(name)+groups.pop(other)
                    break
    labels = list(groups)
    owners = {n:set().union(*(direct[k] for k in keys)) for n,keys in groups.items()}
    roots = {}
    for n in labels:
        parent = next((m for m in labels if m!=n and len(m)>=2 and n.startswith(m)
                       and n[len(m):] in ('支撑','支柱','立柱','面板','边缘','圆角','安装','连接','细节','轮廓','截面','厚度','位置','高度','角度')), None)
        if not parent and owners[n] and len(groups[n])<=2:
            # A sub-profile and its parent often operate on the very same
            # section. Do not merge groups merely because both feed a union.
            shared = [m for m in labels if owners[n] < owners[m] and len(groups[m])>=2
                      and all(stem(f) in {stem(k) for k in groups[m]}-{''} for f in owners[n])]
            if len(shared)==1 and (not any(stem(k) in {stem(f) for f in owners[n]} for k in groups[n])
                                  or n.endswith(('支撑','曲线','轮廓','细节'))):
                parent = shared[0]
        roots[n] = parent or n
    result = defaultdict(list)
    for n, keys in groups.items():
        parent = roots[n]
        seen = {n}
        while parent not in seen and roots[parent]!=parent:
            seen.add(parent)
            parent = roots[parent]
        result[parent].extend(keys)
    return result


def feature_groups(features, tokens, groups):
    """Attribute only local feature regions, never a union of distinct parts."""
    local, result = {}, defaultdict(list)
    for f in features:
        key = f['id']
        refs = tokens[key]
        parents = {local[x] for x in refs if x in local}
        if len(parents)>1 or None in parents:
            local[key] = None
            continue
        if parents:
            name = next(iter(parents))
        else:
            scores = {}
            words = set(key.lower().split('_'))
            for name,keys in groups.items():
                used = refs.intersection(keys)
                if used:
                    scores[name] = len(used)+3*int(name in f['label'])+3*int(any(stem(k) in words for k in used))
            best = [n for n in scores if scores[n]==max(scores.values())]
            name = best[0] if len(best)==1 else None
        local[key] = name
        if name:
            result[name].append(key)
    return result


def parts(design):
    params, features = design.get('parameters',[]), design.get('features',[])
    if not params:
        return []
    ids = [p['id'] for p in params]
    tokens = {f['id']:set(TOKEN.findall(f['expr'])) for f in features}
    direct = {k:{f for f,used in tokens.items() if k in used} for k in ids}
    declared = {p['id']:section(p['area']) for p in params if p.get('area')}
    main = [k for k in ids if declared.get(k)==WHOLE]
    axes = {str(c.get('target','')).strip() for c in design.get('checks',[]) if c.get('metric') in ('x','y','z')}
    if not main:
        main = [k for k in ids if k in axes and k not in declared]
        if not declared and len(main)<3:
            main = list(dict.fromkeys([*main,*ids[:3]]))[:3]
    fallback = legacy(params,direct,main) if len(declared)!=len(ids) else {}
    raw = defaultdict(list)
    for k in ids:
        n = declared.get(k) or fallback.get(k)
        if n and n!=WHOLE:
            raw[n].append(k)
        elif k not in main:
            main.append(k)
    groups = merge_sections(raw,direct)
    if len(groups)==1 and not main:
        return [dict(label=WHOLE,ids=ids,features=[])]
    regions = feature_groups(features,tokens,groups)
    # Dimensions shared with the overview refer to exactly the same value.
    # Only inherit primary controls where there is one unambiguous owner.
    by_stem = defaultdict(set)
    for n,keys in groups.items():
        for k in keys:
            if stem(k):
                by_stem[stem(k)].add(n)
    order = {f['id']:i for i,f in enumerate(features)}
    result = [dict(label=WHOLE,ids=main or ids[:3],features=[])]
    for n in sorted(groups,key=lambda name:min((order[f] for f in regions[name]),default=len(features))):
        extra = [p['id'] for p in params if p['id'] in main and
                 (by_stem[stem(p['id'])]=={n} or p['label'].startswith(n)) and
                 direct[p['id']].intersection(regions[n])]
        result.append(dict(label=n,ids=groups[n]+extra,features=regions[n]))
    return result
