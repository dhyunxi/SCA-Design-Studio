"""Resolve a proposal at the current commitment, independently of how much chat history was requested."""
import re
import outcome,requirement_state
from copy import deepcopy
from geometry import demand
from uuid import uuid4

ASK_FIRST=re.compile(r'(?:先问我|等我(?:确认|选择)|由我(?:确认|决定)|让我(?:选|定)|问过我|先确认.{0,8}再)')
PLAN_ONLY=re.compile(r'(?:先不|暂不|不要|无需|不用|别)(?:直接|自动|开始)?(?:做模型|建模|建出来|试建|生成实体|生成模型|执行)|(?:只|先)(?:要|想|需)?(?:给我|帮我)?(?:看看|看|给|出|讨论|讨论一下)?(?:方案|思路|提案|分析|诊断|建议)')
DIRECT=re.compile(r'(?:直接|现在|马上|请|帮我|先给我|开始|可以|继续|立刻|就按).{0,12}(?:做一[版个份]|建模|建一[版个份]|做出来|试建|生成实体|出模型)|^(?:做一[版个份]|建一[版个份]|生成一[版个份]|制作一[版个份])')
READ_ONLY=re.compile(r'(?:只(?:要|想|需)?(?:分析|诊断|解释|检查|测量)|(?:不|不要|先别|请勿|无需)(?:修改|动|改动)(?:原设计|模型|原件|任何|参数|文件|原稿))')
REFERENCE=re.compile(r'照着|按照?图(?:片|纸)?(?:复|建|制|做)|复刻|还原|一比一|复制|重建图')
CATEGORIES={'fact':'补充事实','choice':'选择结果','scope':'调整要求','reference':'确认图中结构','optional':'可稍后再定'}
def user_words(request):
    # The UI repeats each question before its answer. Alternatives in the question are not instructions.
    return re.sub(r'(?ms)^问题 \d+　.*?^我的回答　', '', request).strip()

def prompt_id(s):
    return (s.get('inspection') or {}).get('ask_id') or (s.get('draft') or {}).get('ask_id')

def inbound(s,b,request,a):
    expected=prompt_id(s)
    reply=b.get('reply_to')
    if reply:demand(reply==expected,'这组问题已关闭，请按当前方案回答。')
    answered=bool(expected and '我的回答　' in request)
    if expected:request=user_words(request)
    delivery=b.get('delivery','auto')
    demand(delivery in ('auto','proposal','build'),'无效的试建方式。')
    mode=b.get('mode','revise')
    if mode!='diagnose' and re.search(r'只(?:想|要)?(?:比较|试调)|(?:生成|做|建|看)(?:一份|一个|一版)?(?:副本|试稿|对照版)',request):mode='compare'
    elif READ_ONLY.search(request) and not (mode=='compare' or '副本' in request):mode='diagnose'
    if expected and (s.get('inspection') or {}).get('ask_id')==expected and delivery=='auto' and not DIRECT.search(request):
        mode='diagnose'
    if (delivery=='auto' and mode=='revise' and not answered and not b.get('repair') and
            not b.get('inspiration') and not b.get('ideas') and outcome.asks_only(request)
            and not outcome.image_request(request) and not ASK_FIRST.search(request)):mode='diagnose'
    carry=bool(a and a.get('ask_id') and a.get('continue_after_answer') and not (s.get('inspection') or {}).get('ask_id'))
    if delivery=='auto' and (carry or DIRECT.search(request) or b.get('repair') or b.get('inspiration')
            or outcome.MAKE.search(request) or outcome.GEOM_GOAL.search(request)):delivery='build'
    if PLAN_ONLY.search(request) or mode=='diagnose':delivery='proposal'
    return mode,delivery,expected

def ask_context(ctx,a):
    if a and a.get('ask_id') and a.get('design',{}).get('questions'):
        d=a['design']
        ctx['open_questions']=dict(id=a['ask_id'],questions=d['questions'],scope=d.get('clarifications',[]),
            next_step='build' if a.get('continue_after_answer') else 'proposal')
        if a.get('open_brief'):ctx['open_brief']=a['open_brief']

def resolve(d,ctx,turn):
    """A defaultable difference may accompany a usable draft, but never excuses a missing shape or a conflict."""
    gate=requirement_state.clarification(ctx,d) if not d.get('questions') else None
    if gate:
        d['questions']=gate['questions'];d['clarifications']=gate['clarifications']
    choices=d.get('clarifications',[])
    require=bool(ASK_FIRST.search(user_words(ctx['request'])))
    ready=bool(d.get('features') and d.get('checks'))
    mode=ctx['mode']
    next_step=d.pop('next_step','proposal')
    want=turn['delivery']=='build' or (turn['delivery']=='auto' and (ready or next_step=='build' or turn.get('goal') in (*outcome.SHAPES,'auto')))
    if mode=='diagnose' or PLAN_ONLY.search(user_words(ctx['request'])) or (require and not d.get('questions')):want=False
    original=ctx.get('open_questions',{})
    qs=[];notes=[];resolved=[]
    for i,q in enumerate(d['questions']):
        item=choices[i] if i<len(choices) else {}
        kind=item.get('category','fact')
        reason=item.get('reason','')
        needs=item.get('needed_for','geometry')
        explicit=kind in ('scope','reference') or item.get('priority')=='user' or require
        defer=(kind=='optional' or needs=='later' or
               (needs=='commit' and mode=='compare') or
               (kind=='choice' and item.get('priority')=='delegated'))
        if ready and defer and not explicit and reason:
            notes.append(dict(question=q,note=reason,subject=item.get('subject',''),
                  before_adoption=bool(needs=='commit' and kind!='optional' and item.get('priority')!='delegated')))
            continue
        qs.append(q)
        resolved.append(dict(item,id=uuid4().hex,category=kind if kind in CATEGORIES else 'fact'))
    # An image used as reference geometry needs a structural reading. Inspiration and text drawings differ.
    images=any(str(v.get('type','')).startswith('image/') for v in ctx.get('attached_now',[]))
    if images and REFERENCE.search(ctx['request']) and not original and not any(x.get('category')=='reference' for x in resolved):
        qs.insert(0,'我对图中结构的理解是否正确？'+d.get('summary','')[:210])
        resolved.insert(0,dict(choices=['结构理解正确','我补充结构'],suggested='',category='reference',
               reason='确认后再按图中的部件和连接方式建立实体。',id=uuid4().hex))
    d['questions']=qs;d['clarifications']=resolved
    if notes:
        d['deferred']=notes
        for item in notes:
            if item['note'] not in d['assumptions']:d['assumptions'].append(item['note'])
    if require and not qs and ready and mode!='diagnose':
        qs.append('按这个方案继续建模吗？')
        resolved.append(dict(id=uuid4().hex,category='scope',priority='user',subject='设计方向',
            reason=d.get('summary','')[:200],choices=['继续建模','先调整方案'],suggested=''))
    if not qs and not ready:raise ValueError('本次只有说明，没有可供试建的特征与尺寸。请补充目标或提出完整的建模方案。')
    frame=dict(goal=turn.get('goal','model' if want else 'proposal'),step='ask' if qs else 'build' if want else 'proposal',
        continue_after_answer=bool(want or (require and turn['delivery']!='proposal')),ask_id=turn['id'] if qs else None,
        basis=dict(baseline=ctx.get('baseline'),decision_events=[v['event'] for v in ctx['decisions']],
                   face=(ctx.get('selected_face') or {}).get('id'),answer_to=original.get('id')))
    if qs:
        brief=deepcopy(ctx.get('open_brief') or {})
        if not brief:
            brief=dict(request=ctx['request'],documents=ctx.get('document',''),files=ctx.get('attached_now',[]))
        brief['answers']=(brief.get('answers',[])+([user_words(turn['request'])] if original else []))[-8:]
        frame['open_brief']=brief
    return frame
