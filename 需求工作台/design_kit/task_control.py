"""Local task progress and recovery metadata. Never stores provider configuration."""
from copy import deepcopy
import hashlib,json,math

REV=1
WINDOW=24
STALL_LIMIT=4


class Cancelled(RuntimeError):
    def __init__(self):
        from .failure_state import classify
        self.failure=classify('CancelledError')
        super().__init__('任务已停止，未采用本轮未完成结果。')


class NoProgress(RuntimeError):
    def __init__(self,reason):
        from .failure_state import classify
        self.failure=classify('NoProgress')
        self.reason=reason
        super().__init__('本轮未看到可核实的进展，已停止重复尝试。已通过的版本保留，请核对失败证据后调整方案。')


def active(watch):
    if hasattr(watch,'ensure_active'):watch.ensure_active()


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode('utf8')).hexdigest()


class Progress:
    def __init__(self,state=None):
        self.rows=[];self.stale=0;self.stopped=''
        if state is not None:
            if (not isinstance(state,dict) or state.get('schema_version')!=REV
                or not isinstance(state.get('rows'),list) or len(state['rows'])>WINDOW
                or type(state.get('stale')) is not int or not 0<=state['stale']<=STALL_LIMIT
                or state.get('stopped') not in ('','repeated_state','cycle','no_improvement')):
                raise ValueError('进展检查点不完整，请按当前条件重新开始。')
            for row in state['rows']:
                if (set(row)!={'stage','version','issue','measure','passed'} or
                    any(not isinstance(row[k],str) for k in ('stage','version','issue')) or
                    type(row['passed']) is not bool or not isinstance(row['measure'],dict) or
                    any(k not in ('intersection_mm3','distance_mm') or type(v) not in (int,float) or not math.isfinite(v)
                        for k,v in row['measure'].items())):
                    raise ValueError('进展检查点条目无效。')
            self.rows=deepcopy(state['rows']);self.stale=state['stale'];self.stopped=state['stopped']

    def snapshot(self):
        return dict(schema_version=REV,rows=deepcopy(self.rows),stale=self.stale,stopped=self.stopped)

    def ensure(self):
        if self.stopped:raise NoProgress(self.stopped)

    def observe(self,stage,version,report):
        self.ensure()
        detail=report.get('detail') or {}
        issue=digest([detail.get('code') or report.get('error_kind') or report.get('kind','unknown'),
                      detail.get('feature'),sorted(detail.get('components') or [])])
        measure={}
        for item in report.get('observations',[]):
            for key in ('intersection_mm3','distance_mm'):
                value=item.get(key)
                if type(value) in (int,float) and math.isfinite(value):
                    measure[key]=max(measure.get(key,0),value)
        passed=bool(report.get('ok'))
        row=dict(stage=stage,version=version,issue=issue,measure=measure,passed=passed)
        boundary=next((i+1 for i in range(len(self.rows)-1,-1,-1) if self.rows[i]['passed']),0)
        pending=self.rows[boundary:]
        previous=next((r for r in reversed(pending) if r['issue']==issue and not r['passed']),None)
        improved=bool(previous and measure and measure.keys()==previous['measure'].keys()
                      and all(measure[k]<=previous['measure'][k] for k in measure)
                      and any(measure[k]<previous['measure'][k]-1e-6 for k in measure))
        # A new error message or stage alone is not evidence that geometry improved.
        self.stale=0 if passed or improved else min(STALL_LIMIT,self.stale+1)
        failures=[r for r in pending if not r['passed']]
        repeated=next((r for r in reversed(failures) if r['version']==version and r['issue']==issue),None)
        if not passed and not improved:
            if repeated and len(failures)>=2 and failures[-1]['version']!=version:self.stopped='cycle'
            elif sum(r['version']==version and r['issue']==issue for r in failures)>=2:self.stopped='repeated_state'
            elif self.stale>=STALL_LIMIT:self.stopped='no_improvement'
        self.rows=(self.rows+[row])[-WINDOW:]
        self.ensure()
        return dict(state='passed' if passed else 'improved' if improved else 'unverified',stale=self.stale)


def observe(watch,stage,version,report):
    active(watch)
    budget=getattr(watch,'budget',None)
    progress=getattr(budget,'progress',None)
    if progress is None:return
    try:return progress.observe(stage,version,report)
    finally:
        if hasattr(watch,'save_control'):watch.save_control()


def checkpoint(basis,stage,budget):
    body=dict(schema_version=REV,basis=basis,stage=stage,budget=budget.snapshot())
    return dict(body,stamp=digest(body))


def restore(point,basis):
    if not point:return None
    body={k:v for k,v in point.items() if k!='stamp'}
    if (point.get('schema_version')!=REV or point.get('basis')!=basis
        or point.get('stage') not in ('modeling','building','exporting','checking')
        or point.get('stamp')!=digest(body)):
        raise ValueError('任务检查点或当前条件已改变，请按当前要求重新开始。')
    return deepcopy(point['budget'])
