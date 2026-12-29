"""Bring the visible working copy into a request without changing the verified model."""
from copy import deepcopy
import math
import re

import model_api
import outcome
import time
import foresight
import partmap
import memory
from geometry import demand

IDEAS = re.compile(r'没(?:有)?(?:什么|太多|具体|特别的)?(?:思路|想法|主意)|找(?:点|些)?灵感|(?:给|想|来|看|推荐).{0,9}(?:两|二|几|多|2)[个种套份款].{0,6}(?:方案|思路|方向|构思)|帮我出出主意')


def wants_ideas(b, text, awaiting):
    if awaiting or b.get('inspiration') or b.get('repair') or b.get('mode') == 'diagnose':
        return False
    return b.get('ideas') is True or outcome.image_request(text) or (
        b.get('delivery', 'auto') == 'auto' and IDEAS.search(text) is not None
        and not re.search(r'不要.{0,4}(?:多个|方案)|直接.{0,4}(?:做|建模)', text))


def selection(s,b):
    """A choice points to one earlier proposal in this design, including its initial brief."""
    picked=b.get('inspiration')
    if not picked:
        return None
    demand(isinstance(picked,dict) and type(picked.get('index')) is int,'请重新选一下想尝试的方向。')
    row=next((r for r in s.get('dialogue',[]) if r['id']==picked.get('id') and
              r.get('kind')=='ideas' and r.get('status')=='plan'),None)
    i=picked['index']
    demand(row and 0<=i<len(row.get('milestones',[])),'这个方向已经不可用，请重新选择。')
    item=row['milestones'][i]
    chosen=dict(title=item['title'],brief=row.get('request','')[:12000],
                proposal=item['request'],source=row['id'],index=i)
    sketch=clean_sketch(item.get('sketch'))
    if sketch:chosen['sketch']=sketch
    return chosen


def capture(s, a, b, ctx):
    """Distinct fields for manual intent, an approximate hit and measured STEP evidence."""
    raw = b.get('surface')
    if not isinstance(raw, dict) or not a:
        return
    d = a['design']
    if d.get('questions') or not d.get('features'):
        return
    copy = foresight.with_edits(d,raw.get('values',{}),s['locks'])
    focus = raw.get('focus')
    items = []
    frame = {}
    if raw.get('part'):
        section = next((part for part in partmap.parts(d)[1:] if part['label']==raw['part']),None)
        if section and (not focus or focus in section['ids']):
            frame['part'] = dict(label=section['label'],ids=section['ids'])
    for prev,p in zip(d['parameters'],copy['parameters']):
        key=p['id']
        if p['value'] != prev['value']:
            items.append(dict(id=key,label=p['label'],unit=p['unit'],before=prev['value'],value=p['value']))
            p.update(origin='manual',evidence='本次手调，仍在预览')
            p.pop('prior_origin',None)
        if key==focus:
            frame['focus']={k:p.get(k) for k in ('id','label','unit','value','area')}
    if items:
        frame['changes']=items
        # The fallback in case of an intervening question must also be the adjusted design.
        ctx['pending']=memory.design_view(copy)
    hit=raw.get('hit')
    if isinstance(hit,dict):
        box=hit.get('bbox')
        if isinstance(box,list) and len(box)==6 and all(type(v) in (float,int) and math.isfinite(v) and abs(v)<1e8 for v in box):
            frame['preview_target']=dict(kind=str(hit.get('type',''))[:32],bounds=box,
                 scope=str(hit.get('scope',''))[:35])
    if frame:
        ctx['on_canvas']=dict(**frame,verified=False)


def clean_sketch(raw):
    """Only bounded, numeric linework. Unusable sketches fall back to the text comparison."""
    if not isinstance(raw,dict):
        return None
    paths=[]
    for shape in (raw.get('paths') or [])[:12]:
        if not isinstance(shape,dict):
            continue
        points=shape.get('points')
        kind=shape.get('kind')
        if kind not in ('body','void','line','context') or not isinstance(points,list):
            continue
        if len(points)%2 or not (4 if kind=='line' else 6)<=len(points)<=96:
            continue
        if not all(type(n) in (float,int) and math.isfinite(n) and -1<=n<=101 for n in points):
            continue
        paths.append(dict(kind=kind,points=[round(max(0,min(100,x)),2) for x in points]))
    def visible(shape):
        pts=list(zip(shape['points'][::2],shape['points'][1::2]))
        area=sum(x*v-u*y for (x,y),(u,v) in zip(pts,pts[1:]+pts[:1]))
        return shape['kind']=='body' and abs(area)>=8
    if not any(visible(x) for x in paths):
        return None
    return dict(view=str(raw.get('view',''))[:12],paths=paths)


def clean_ideas(reply,require_sketch=False):
    rows=[]
    for choice in reply.get('ideas',[])[:3]:
        if not isinstance(choice,dict):
            continue
        row={k:str(choice.get(k,'')).strip()[:limit] for k,limit in [('title',22),('reason',105),('request',500)]}
        if all(row.values()) and row['title'] not in [x['title'] for x in rows]:
            row['sketch']=clean_sketch(choice.get('sketch'))
            if require_sketch and (not row['sketch'] or any(x['sketch']['paths']==row['sketch']['paths'] for x in rows)):continue
            rows.append(row)
        if len(rows)==2:
            break
    return rows


def ideas(ctx,image,watch,basis,receipts=None):
    reference=ctx.get('goal')=='reference'
    request=ctx.get('request','')
    if reference and outcome.PHOTO.search(request):
        raise ValueError('当前工作台可以画结构线稿，尚未接入照片搜索或写实渲染。可以改为“先给我一张结构草图”。')
    count=1 if ctx.get('single_for_build') or reference and not outcome.TWO.search(request) else 2
    ctx=dict(ctx,task='compare_ideas',sketch_count=count)
    for attempt in range(2):
        if attempt:
            watch.announce('repairing_sketch')
            ctx['missing_delivery']=f'上轮只得到 {len(rows)} 个有效方向，需要补齐 {count} 个不同方向。每张图必须有清晰、不共线的主体轮廓。'
        reply,info=model_api.infer(ctx,image,watch)
        if receipts is not None:
            receipts.append({**info,'at':time.strftime('%Y-%m-%d %H:%M:%S'),'task':'repair_sketch' if attempt else 'compare_ideas'})
        watch.announce('validating')
        rows=clean_ideas(reply,require_sketch=reference)
        if len(rows)>=count:break
    demand(len(rows)>=count,'没有得到能打开的参考线稿，已保留原设计。' if reference else '没有得到两个不同的方向，原设计未改变。')
    summary='参考线稿 · '+rows[0]['title'] if reference and count==1 else str(reply.get('summary','')).strip()[:200]
    return dict(basis=basis,kind='ideas',goal=ctx.get('goal','ideas'),brief=request[:12000],
                summary=summary,milestones=rows[:count]),info
