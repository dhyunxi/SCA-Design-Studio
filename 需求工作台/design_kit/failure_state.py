"""Typed failure routing across worker, rehearsal and workflow boundaries.

No exception text is copied into this contract. Existing error messages stay in
their original records; routing relies on error types and structured findings.
"""
from copy import deepcopy

REV=1
ROUTES={
    'environment':('environment_check',False,'运行依赖或输入文件不可用','先核对解释器、依赖和本次输入文件，再重试工具。'),
    'access':('access_check',False,'本机文件访问受限','先核对本次目录的访问权限，再重试工具。'),
    'timeout':('retry_tool',False,'本机计算超时','保留当前有效版本，核对工具耗时后决定是否重试。'),
    'cancelled':('stop',False,'任务已取消','保留当前有效版本，不再自动继续本轮。'),
    'execution':('inspect_tool',False,'工具执行中断','核对本次工具及进程状态，不据此改动几何。'),
    'constraints':('preserve_constraints',False,'原有条件受到影响','保留原条件，核对冲突及修改范围。'),
    'validation':('inspect_evidence',False,'几何证据尚未核实','先复现检查并核对当前产物，不能直接放宽检查。'),
    'geometry':('repair_geometry',True,'几何或构造未通过','定位失败特征及相邻接口，修正后按原条件复查。'),
    'unknown':('inspect_tool',False,'尚未定位失败层次','先补充工具和失败步骤的证据，再决定是否返修。'),
    'stalled':('inspect_evidence',False,'重复尝试未见进展','保留已通过版本，核对失败证据并调整方案后再开始。'),
    'passed':('continue',False,'检查通过','继续当前阶段。'),
}

def classify(kind,stage='',detail=None):
    code=(detail or {}).get('code','')
    if kind=='NoProgress':category='stalled'
    elif kind in ('ModuleNotFoundError','ImportError','FileNotFoundError'):category='environment'
    elif kind in ('PermissionError',):category='access'
    elif kind in ('timeout','TimeoutError'):category='timeout'
    elif kind in ('cancelled','CancelledError','KeyboardInterrupt'):category='cancelled'
    elif kind in ('interrupted','BrokenPipeError','ConnectionResetError','OSError'):category='execution'
    elif kind=='protected':category='constraints'
    elif kind in ('UncertainGeometry','GeometryMismatch') or code=='unchecked':category='validation'
    elif kind in ('FeatureFailure','ShapeConflict','Clash','PreflightError','UnitValidationError','ValueError','SyntaxError','ArithmeticError','control') or code in (
            'construction','units','collision','detached','blocked','joint','missing_feature','expression'):category='geometry'
    else:category='unknown'
    route,allowed,title,next_action=ROUTES[category]
    return dict(schema_version=REV,category=category,route=route,model_repair_allowed=allowed,
                error_type=kind,stage=stage,finding_code=code,title=title,next_action=next_action)

def exception(exc,stage=''):
    existing=getattr(exc,'failure',None)
    if isinstance(existing,dict) and existing.get('schema_version')==REV:
        result=deepcopy(existing)
        if stage and not result.get('stage'):result['stage']=stage
        return result
    return classify(getattr(exc,'kind','') or type(exc).__name__,stage,
                    getattr(exc,'meta',None) or getattr(exc,'problem',None))

def report(observation):
    if observation.get('ok'):
        route,allowed,title,next_action=ROUTES['passed']
        return dict(schema_version=REV,category='passed',route=route,model_repair_allowed=allowed,
                    error_type='',stage=observation.get('stage','rehearsing'),finding_code='',title=title,next_action=next_action)
    existing=observation.get('failure')
    if isinstance(existing,dict) and existing.get('schema_version')==REV and existing.get('category')!='passed':
        return deepcopy(existing)
    return classify(observation.get('error_kind') or observation.get('kind',''),
                    observation.get('stage','rehearsing'),observation.get('detail'))
