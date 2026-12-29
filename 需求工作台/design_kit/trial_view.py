"""The canvas and follow-up status must describe the same revision that failed.
A display trial is never passed off as a build, or used instead of patch replay.
"""
from copy import deepcopy
import re

ASK=re.compile(r'^(?:请问|帮我看(?:下|一下)|现在|那|所以|已经|这个|模型|目前|请)*(?:进展(?:如何|怎么样|到哪了|到哪里了)?|进度(?:怎么样|如何|到哪了)?|(?:进行|修|做|改|建模|处理)到哪(?:里|一步)?了?|(?:做|修|补|改|处理|修复|完成|建模|生成|导出|检查)(?:好|完|好了|完了|了|完毕)?(?:了没有|没有|了吗|没|嘛|吗)|好了没(?:有)?|怎么样了)[呢啊吗嘛。！？?! ]*$')

def question(b):
    return (not any(b.get(k) for k in ('files','image','document','methods','repair','ideas','face','inspiration','reply_to','release'))
        and ASK.fullmatch(str(b.get('text','')).strip()))

def shown(a):
    """Old receipts can be reconstructed if the guarded edit history matches exactly."""
    raw=a.get('design') if a else None
    if not raw or a.get('build') or raw.get('questions') or raw.get('manual_override'):return raw
    run=(a.get('trace') or {}).get('rehearsal') or {}
    if run.get('success') is not False or not run.get('attempts'):return raw
    import prebuild,cad_debug
    from design_kit import local_work
    row=run['attempts'][-1]
    view=run.get('trial') or {}
    if view and row.get('version')==view.get('layout') and prebuild.signature(view['design'])==view.get('version'):
        if view.get('initial')==prebuild.signature(raw):return view['design']
    check=row.get('check') or {}
    if not check.get('join_plan') or not check.get('actual'):return raw
    try:
        d=raw
        if row.get('version')!=prebuild.signature(d):
            retry=cad_debug.reopen(run,deepcopy(raw),{'locked':a.get('locks') or {}},a.get('rules') or {},lambda _:None)
            if not retry:return raw
            d=retry[0]
        if row.get('version')==prebuild.signature(d):return local_work.current_for(d,check)
    except (ArithmeticError,KeyError,IndexError,TypeError,ValueError,RuntimeError):pass
    return raw

def details(row):
    r=row.get('check') or {}
    if row.get('action')=='need_choice' and row.get('result'):return row['result'][:190]
    if r.get('failed_sample'):
        return '换一组尺寸复测时，'+r['failed_sample']['issue'][:175]
    if r.get('control'):return r['error'][:175]
    if r.get('wrong_extents'):
        parts=[]
        for k,q in r['wrong_extents'].items():
            if k not in ('x','y','z'):continue
            label='初估' if k in r.get('editable',[]) else '核对值'
            parts.append(f"{k.upper()} 向实测 {q['measured']:g} mm，{label} {q['target']:g} mm")
        if parts:return '，'.join(parts)+'。'
    return str(r.get('error',''))[:185]

def status(s,stream=None):
    if stream and s.get('pending_action') and not stream.snapshot()['done']:
        activity=stream.snapshot()
        notes=[q['text'] for q in activity.get('notes',[]) if not q['text'].startswith('还在进行中')]
        return '还在进行中。'+(notes[-1] if notes else '正在准备本轮设计。')
    a=s.get('draft') or (s['history'][-1] if s['history'] else {})
    issue=s.get('blocked_draft') or a
    run=(issue.get('trace') or {}).get('rehearsal') or {}
    if s.get('error') and not run.get('success') and run.get('attempts'):
        return '还没有完成。'+details(run['attempts'][-1])+('当前仍显示上次核对通过的模型。' if a.get('build') else '当前是试建稿。')+'回复「继续」可接着修。'
    if s.get('error'):
        from timeline import public_error
        return '这次没有完成。'+public_error(s['error'])[:180]+('上次的模型还在。' if a.get('build') else '')
    receipt=a.get('receipt') or {}
    report=a.get('report') or {}
    if a.get('build') and receipt.get('valid') and receipt.get('step') and (report.get('pair') or {}).get('ok'):
        actual=report.get('actual') or {}
        return '已建好并重新打开 STEP 核对通过。'+('当前外形为 '+' × '.join(f"{actual[k]:.3f}".rstrip('0').rstrip('.') for k in 'xyz')+' mm。' if all(k in actual for k in 'xyz') else '')
    if s.get('stage')=='clarify':return '还在等你确认。'+str((a.get('design') or {}).get('questions',[''])[0])
    return '还没有经过实体和 STEP 核对的结果。'
