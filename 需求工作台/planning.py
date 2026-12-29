"""Read-only project planning. Its response has no features or write permissions."""
import ast
import re
import model_api
import criteria
import memory
import timeline
from geometry import demand

PLAIN_NEXT=re.compile(r'(?:好[的啊]?[,， ]*)?(?:请|你|帮我)?(?:继续(?:吧|推进|下一步)?|下(?:一|个)步(?:该|要|可以|我该|我们)?(?:怎么做|做什么|做啥|呢|怎么办|怎么推进)?|接下来(?:该|我该|我们)?(?:怎么做|做什么|做啥|呢|怎么办|怎么推进)|(?:给我|帮我)?(?:规划|安排)(?:一下)?下一步)[。！!？?…\s]*')

def wants_plan(s,b,a):
    if b['op']=='plan':return True
    return (b['op']=='generate' and a and not a['design'].get('questions') and not b.get('reply_to')
            and not (s.get('inspection') or {}).get('ask_id') and b.get('delivery','auto')=='auto'
            and not any(b.get(k) for k in ('files','face','repair','image','document','release','methods','plan','ideas','inspiration'))
            and PLAIN_NEXT.fullmatch(str(b.get('text','')).strip()) is not None)

def signature(d):
    # Renaming a proposal or changing its prose is not a repair.
    def canonical(expr):
        try:return ast.dump(ast.parse(expr.strip(),mode='eval'))
        except (ValueError,SyntaxError,RecursionError):return expr
    return criteria.identity(dict(parameters=[(p['id'],float(p['value']),p['unit']) for p in d.get('parameters',[])],
        features=[(f['id'],canonical(f['expr'])) for f in d.get('features',[])],
        components=[(c['id'],c['body'],c['parent'],c['position'],c['axis'],c['travel'],c.get('rotation_axis','none'),c.get('contact')) for c in d.get('components',[])],
        checks=[(x['metric'],canonical(x['target'])) for x in d.get('checks',[])]))

def basis(s,a):
    if not a:return None
    return criteria.identity([a['design'],s.get('locks'),a.get('rules'),memory.active(s)])

def context(s,b,a,rules):
    d=a['design']
    demand(d.get('features') and not d.get('questions'),'先补充当前设计的问题。')
    request=str(b.get('text') or '根据现有设计，帮我规划下一步。').strip()[:1200]
    ctx=dict(task='next_plan',request=request,mode='diagnose',locked=s['locks'],protections=rules,
             use_history=b.get('history',True) is not False)
    memory.context(s,s.get('draft'),ctx,ctx['use_history'])
    ctx['project']=dict(title=d['title'],summary=d['summary'],requirements=d.get('requirements',[]),
        assumptions=d.get('assumptions',[]),features=d['features'],expected_checks=d['checks'],
        parameters=[{k:p.get(k) for k in ('label','value','unit','origin')} for p in d.get('parameters',[])],
        stage=s['stage'],tried=a.get('mode')=='compare',saved=not s.get('draft'))
    if a.get('report'):
        ctx['measured']=dict(actual=a['report']['actual'],required=a['report'].get('criteria',{}).get('required',{}).get('state'))
    if s.get('error'):ctx['build_issue']=timeline.public_error(s['error'])
    if b.get('observation'):ctx['local_preview']=str(b['observation'])[:520]
    if ctx['use_history']:
        rows=[x['request'][:700] for x in s.get('dialogue',[]) if x.get('op')=='generate'
              and x.get('request') and not x.get('repair') and not PLAIN_NEXT.fullmatch(x['request'])]
        ctx['brief_history']=rows[:1]+rows[1:][-4:]
    return ctx

def answer(ctx,watch,stamp):
    plan,info=model_api.infer(ctx,None,watch)
    watch.announce('validating')
    rows=[]
    for step in plan.get('milestones',[])[:4]:
        if not isinstance(step,dict):continue
        fields={k:str(step.get(k,'')).strip()[:n] for k,n in [('title',36),('reason',160),('request',440)]}
        if all(fields.values()):rows.append(fields)
    demand(rows,'没有得到可操作的下一步，当前工作未改变。')
    return dict(basis=stamp,summary=str(plan.get('summary','')).strip()[:500],milestones=rows),info

