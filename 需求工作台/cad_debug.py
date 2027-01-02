"""Short-lived CAD debugging state. Only observations and public actions enter a turn."""
from design_kit import repair_book
from copy import deepcopy
import cad_probe

DEBUG_GUIDE="""你在工作台的返修模式中。原任务请查 open_brief 与 design.requirements。“继续”指接手失败的设计。先找最早出错的构造及其依赖，再对照实际几何解决根因。prior 中的测量只适用于对应版本。保持功能、独立部件、运动和尺寸关联。禁止靠删功能、撤检查或只改文字通过。
若 issue.detail.code=missing_feature，依据原提案的孔数、盲孔或空腔参数，对照实际切除结果。保留原切除与刀具标识。查看未被用到的深度、壁厚和开口方向，恢复实际形状，禁止改名、仅引用参数或删除原要求。
当证据已够时直接返回 patch。看不出轴线、干涉来源、选边或缺失特征时，先返回 action=inspect，tools 一次并列最多三条，每条 ids 最多五项，其余数组空。可读取、写临时文件和试跑命令，结果在下一次 prior 中。manual 传手册键；source 传特征或零件 id；replay、edges、cylinders 传特征 id，测局部包围盒、边、圆柱面；overlap 传两个特征 id 测切削前基体与刀具的相交体积；placement 传零件实例 id 查装配坐标；fit 传两个实例 id 测间距、交叠和圆柱配合；travel 传移动件和障碍件实例 id 抽查直线运动。遇到边选择数量不对或倒角失效，先 inspect 查出错步骤的输入实体 edges 和 selector 手册，按边的位置修正，不能删掉造型。若连续出现同类干涉，优先 inspect 查目标和相邻件世界位置，核对运动件和障碍物。没有必要时不用凑次数。不重复查同一版本的相同工具。数值单位 mm、mm³。工具不会代替完整验收。
remaining 含本次请求，最后一次直接修。系统会真实重跑。若局部修改未奏效，应更换构造方法。不得重复提交同一修改。可以 action=rebuild 在 features 给出完整有序的建模程序（各 after 为空），保持原参数、交付 body、装配关系和验收项，沿用其余修改规则。非 inspect 时只有 patch 可使用 tools 中的 edit_file 修改 src/features.sca，其他情况 tools=[]。装配的相对运动必须由各自的实物提供。若缺少运动件或支撑，先考虑用已有件分工，独立的轮体由带间隙的轮孔和支架上的水平轴配合。在已有部件清单未受保护时，确有需要可用 additions 补充缺失的零件实例。每项字段与 components 一致，沿用装配坐标，父件必须存在，共用实体特征可多次安装，axis="fixed"、travel="0"、rotation_axis 指明转轴或 none。可将原来连成一体的壳与轮拆成带轴的壳和独立轮体，不能保留锁死在壳上的轮子。尽量保留原安装面和包围范围，同时修同类实体。含紧固件总数不超过 24，未补件时 additions=[]。
只有 editable_estimates 非空时，工作台已确认相应方向是初稿自行估计的外形，用户没有给出尺寸。先判断是几何错误，还是将设计参数误作实际外形。几何有误用 patch，若只有外形公式有误，使用 derive，extents 为各个错误方向的 {metric,target}，逐轴用参数推导世界坐标最大值减最小值。注意旋转阵列不一定占满节圆，轮廓外伸或安装高度也要计入。使用 max(a,b) 而非 math.max。从 issue.observations.limits 确认两侧是哪一件，公式用已有参数和 math.radians、math.sin、math.cos 等，不能用实测值做常数或调外观来凑数字。系统会另选两组参数完整试建。derive 时不改模型和其他要求，构造改变可在同一 patch 中联动更正 editable_estimates 中确实受影响的方向。若 issue.auto_spans 已有建议，优先由系统自动重估，专注于实际问题，不必重新抄公式。
control.lost 是原来驱动实体、现在失去作用的参数。保留用户的所有要求。若它本来是冗余的未确认建议，当前已不用于构造，只剩暂估外形检查，可 action=patch、bindings=[{id:原参数名,target:用仍有效参数推导该值的表达式,reason:为何不是独立量}]，将它明确转成随动读数，其他改动可为空。比如内高由外高和两侧壁厚决定，用 outer_h-2*wall，不能抄当前常数。不能删改用户的参数、校验项、保留结构，不能靠乘零或相互抵消来凑引用。其他情况 bindings=[]。
若 issue.failed_sample，先解决它显示的真实故障。先读所需文件，用 command 实测基本算式或 sca run 参数=值。执行代码错误应以实际输出判定。prior 保留的失败表达式请勿重复。除已确认冲突外，自行重试，不需用户选择技术细节。summary 只写所查部位或实际改动，不要写思维过程。"""

def finding(report):
    """Compare like-for-like evidence; a change of error alone does not prove repair."""
    detail=report.get('detail') or {}
    key=[detail.get('code') or report.get('kind'),detail.get('feature'),
         sorted(detail.get('components') or []),[v.get('label') for v in report.get('feature_mismatch',[])]]
    values={}
    for item in report.get('observations',[]):
        for k in ('intersection_mm3','distance_mm'):
            if k in item:values[k]=item[k]
    return dict(key=key,measured=values)

def delta(history,now):
    last=next((a for a in reversed(history) if a.get('changed') and not a.get('rejected')),None)
    if not last:return {}
    before=last.get('finding') or finding(last['check'])
    after=finding(now)
    if before['key']!=after['key']:return dict(state='different_issue',prior_error=last['check'].get('error','')[:180])
    metric={'collision':'intersection_mm3','detached':'distance_mm'}.get(after['key'][0])
    x,y=before['measured'].get(metric),after['measured'].get(metric)
    if x is not None and y is not None:
        return dict(state='improved' if y<x else 'stalled',measure=metric,before=x,after=y)
    return dict(state='stalled' if last['check'].get('error')==now.get('error') else 'same_kind')

def context(d,obs,history,remaining):
    key=repair_book.classify(obs,d)
    detail=obs.get('detail') or {}
    ids=[detail.get('feature'),detail.get('tool'),detail.get('stock'),*(detail.get('components') or [])]
    ids.extend(w.get('feature') for w in obs.get('warnings',[]))
    prior=[]
    for row in history[-5:]:
        item={k:row[k] for k in ('action','result','changed','rejected','bad_input','change_set','failed_sample') if k in row}
        item.update(version=row['version'][:12],error=str(row['check'].get('error',''))[:300])
        if 'tools' in row:
            item['tools']=row['tools']
            if row in history[-3:]:item['measurements']=row.get('measurements',[])
        prior.append(item)
    change=delta(history,obs)
    if change.get('state')=='stalled':change['next']='同一问题没有改善，改查其他证据或换构造方法。'
    return dict(remaining=remaining,prior=prior,change=change,manual=repair_book.read(key),manual_topics=list(repair_book.TOPICS),
                source=cad_probe.source(d,list(dict.fromkeys(i for i in ids if i))))

def inspect(d,row,patch,attempts,watch):
    commands=patch.get('tools') or []
    if not 1<=len(commands)<=3 or any(not 1<=len(c.get('ids',[]))<=5 for c in commands):
        row['rejected']='请一次指定 1 到 3 条工具与所查对象的 id。'
        return
    previous=[q for a in attempts[:-1] if a['version']==row['version'] for q in a.get('tools',[])]
    # A scratch script can be edited and re-run without changing the CAD revision.
    fresh=[q for q in commands if q not in previous or q.get('tool') in ('command','read_file','write_file','edit_file','search_files','list_files')]
    if not fresh:
        row['rejected']='相同构造已有这项测量，直接用结果修正。'
        return
    if hasattr(watch,'announce'):watch.announce('inspecting_shape')
    row['tools']=fresh
    from design_kit import local_work
    local=[q for q in fresh if q['tool'] in local_work.TOOLS]
    other=[q for q in fresh if q['tool'] not in local_work.TOOLS]
    desk=getattr(watch,'desk',None)
    if local and not desk:raise ValueError('当前项目文件夹不可用。')
    row['measurements']=[dict(desk.execute(q,d,getattr(watch,'rules',{}),watch),request=q['ids'][0][:170]) for q in local]
    if other:row['measurements']+=cad_probe.request(d,other,watch)

def diagnostics(attempts):
    return dict(inspections=sum(bool(q.get('tools')) for q in attempts),
                estimates=sum(q.get('action')=='derive' and not q.get('rejected') for q in attempts),
                edits=sum(q.get('action') in ('patch','rebuild') and not q.get('rejected') for q in attempts),
                manuals=list(dict.fromkeys([q['manual'] for q in attempts if q.get('manual')]+
                    [v['source'] for q in attempts for v in q.get('measurements',[]) if v.get('source')])))

def prepare_history(rows):
    return [{**{k:a[k] for k in ('version','action','result','changed','rejected','tools','measurements','bad_input','change_set','failed_sample') if k in a},
             'finding':a.get('finding') or finding(a['check']),'check':{'error':a['check'].get('error','')[:260]}}
            for a in rows[-4:] if a.get('action') or a.get('rejected')]

def stamp(d,rules,ctx):
    import criteria
    return criteria.identity(dict(geometry={k:d.get(k) for k in ('features','parameters','components','checks','probes','retained','interface_policy',
                                                               'readouts','requirements','base_parts','fit_checks','part_tests','joinery')},
                                  locked=ctx.get('locked',{}),rules=rules))

def reopen(previous,d,ctx,rules,guard):
    """Replay the approved edit protocol only. A checkpoint is not a trusted replacement model."""
    from prebuild import apply_patch,geometry_key
    import motion_contract
    point=(previous or {}).get('checkpoint')
    if (not isinstance(point,dict) or point.get('stamp')!=stamp(d,rules,ctx)
        or not isinstance(point.get('edits'),list) or len(point['edits'])>12
        or not isinstance(point.get('history'),list) or not isinstance(point.get('candidate'),str)):return None
    trial=deepcopy(d);seen={geometry_key(trial)}
    try:
        for step in point['edits']:
            if step['action']=='local_motion':trial=motion_contract.correct(trial,ctx)[0]
            else:
                from design_kit import repair_checks,rulebook
                axes=rulebook.eligibility(trial,ctx,rules)
                trial=apply_patch(trial,step,rules,ctx.get('locked',{}),ctx)
                trial=repair_checks.bind(trial,step.get('bindings'),d,ctx,rules,axes)
                if step.get('extents'):trial=repair_checks.proposal(trial,step['extents'],axes)
            guard(trial)
            seen.add(geometry_key(trial))
        if geometry_key(trial)!=point['candidate']:return None
    except (KeyError,TypeError,ValueError,SyntaxError,ArithmeticError):
        return None
    return trial,deepcopy(point['edits']),deepcopy(point['history']),seen
