"""M4 offline control-flow regressions. No CAD or provider requests."""
from copy import deepcopy
import json
from pathlib import Path
import sys,tempfile,unittest,io
from queue import Queue
from types import SimpleNamespace
from unittest.mock import patch,Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'需求工作台'))
from design_kit import task_control as tc,local_work
import agent_loop,cad_debug,prebuild,execution,model_contract,workflow as wf


def design():
    return dict(title='接续测试',summary='测试方块',questions=[],assumptions=[],requirements=[],
                parameters=[dict(id='width',label='宽',value=10,unit='mm',origin='suggested')],
                features=[dict(id='block',label='方块',expr='scad.make_box_rsolid(width,10,10)')],
                checks=[dict(metric='x',target='width')],probes=[],components=[],retained=[])


def failure(value=None):
    return dict(ok=False,kind='Clash',detail=dict(code='collision',components=['tray','shell']),
                observations=[] if value is None else [dict(intersection_mm3=value)])


class ProgressTests(unittest.TestCase):
    def test_same_geometry_across_stages_stops_at_third_check(self):
        p=tc.Progress()
        p.observe('group','a',failure());p.observe('rehearsing','a',failure())
        with self.assertRaises(tc.NoProgress) as caught:p.observe('checking','a',failure())
        self.assertEqual(caught.exception.reason,'repeated_state')
        self.assertEqual(caught.exception.failure['category'],'stalled')

    def test_a_b_a_cycle_survives_stage_change(self):
        p=tc.Progress()
        p.observe('group','a',failure());p.observe('rehearsing','b',failure())
        with self.assertRaises(tc.NoProgress) as caught:p.observe('checking','a',failure())
        self.assertEqual(caught.exception.reason,'cycle')

    def test_changing_error_text_or_type_does_not_prove_progress(self):
        p=tc.Progress()
        for i in range(3):p.observe('group',str(i),dict(ok=False,kind='kind'+str(i),error='PRIVATE TEXT'))
        with self.assertRaises(tc.NoProgress):p.observe('checking','new',dict(ok=False,kind='another'))
        self.assertNotIn('PRIVATE TEXT',json.dumps(p.snapshot()))

    def test_comparable_measurement_improvement_resets_stall(self):
        p=tc.Progress()
        for i,value in enumerate([10,8,6,4,2]):
            result=p.observe('rehearsing',str(i),failure(value))
        self.assertEqual(result['state'],'improved');self.assertEqual(p.stale,0)

    def test_unrelated_measurement_does_not_reset_stall(self):
        p=tc.Progress();p.observe('group','a',failure(10))
        other=failure(1);other['detail']['components']=['different']
        self.assertEqual(p.observe('checking','b',other)['stale'],2)

    def test_success_starts_new_progress_window(self):
        p=tc.Progress();p.observe('group','a',failure());p.observe('group','a',failure())
        p.observe('rehearsing','b',dict(ok=True))
        p.observe('checking','a',failure())
        self.assertEqual(p.stale,1);self.assertFalse(p.stopped)

    def test_bounded_history_and_invalid_state(self):
        p=tc.Progress()
        for i in range(30):p.observe('group',str(i),dict(ok=True))
        self.assertEqual(len(p.snapshot()['rows']),tc.WINDOW)
        bad=p.snapshot();bad['rows'][0]['measure']={'distance_mm':float('nan')}
        with self.assertRaises(ValueError):tc.Progress(bad)

    def test_checkpoint_does_not_reset_halted_progress(self):
        p=tc.Progress();p.observe('group','a',failure());p.observe('group','b',failure())
        with self.assertRaises(tc.NoProgress):p.observe('checking','a',failure())
        with self.assertRaises(tc.NoProgress):tc.Progress(p.snapshot()).ensure()


class RecoveryTests(unittest.TestCase):
    def test_budget_count_and_active_time_survive_idle_restart(self):
        with patch.object(agent_loop.time,'monotonic',return_value=10):
            budget=agent_loop.Budget();budget.spend();budget.spend()
        with patch.object(agent_loop.time,'monotonic',return_value=20):state=budget.snapshot()
        with patch.object(agent_loop.time,'monotonic',return_value=1000):
            restored=agent_loop.Budget(state)
            self.assertEqual(restored.count,2);self.assertEqual(restored.elapsed,10)
            self.assertEqual(restored.spend(9999),agent_loop.MAX_SECONDS-10)
            self.assertEqual(restored.count,3)

    def test_budget_checkpoint_tamper_and_basis_change_rejected(self):
        point=tc.checkpoint('basis','checking',agent_loop.Budget())
        self.assertEqual(tc.restore(point,'basis')['count'],0)
        with self.assertRaises(ValueError):tc.restore(point,'other')
        point['budget']['count']=1
        with self.assertRaises(ValueError):tc.restore(point,'basis')

    def test_invalid_budget_rejected(self):
        state=agent_loop.Budget().snapshot()
        for bad in [dict(state,count=-1),dict(state,elapsed=float('inf')),dict(state,progress=None)]:
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):agent_loop.Budget(bad)

    def test_repair_checkpoint_replays_and_rechecks_guards(self):
        d=design();ctx={'locked':{}}
        step=dict(action='patch',summary='将方块高度由10调整为12，保留宽度驱动关系。',assumptions=[],
                  features=[dict(id='block',label='方块',expr='scad.make_box_rsolid(width,10,12)',after='')],
                  values=[],positions=[],mounts=[],bindings=[],extents=[],additions=[],obsolete=[],tools=[])
        self.assertEqual(set(step),set(model_contract.REPAIR_SCHEMA['required']))
        feature_schema=model_contract.REPAIR_SCHEMA['properties']['features']['items']
        self.assertEqual(set(step['features'][0]),set(feature_schema['required']))
        candidate=prebuild.apply_patch(d,step,{},ctx['locked'],ctx)
        point=dict(stamp=cad_debug.stamp(d,{},ctx),candidate=prebuild.geometry_key(candidate),edits=[step],history=[])
        guard=Mock()
        result=cad_debug.reopen(dict(checkpoint=point),d,ctx,{},guard)
        self.assertEqual(result[0],candidate);self.assertIsNot(result[0],d);guard.assert_called_once()
        self.assertIsNone(cad_debug.reopen(dict(checkpoint=point),d,ctx,{},Mock(side_effect=ValueError('protected'))))
        changed=deepcopy(d);changed['checks'][0]['target']='20'
        self.assertIsNone(cad_debug.reopen(dict(checkpoint=point),changed,ctx,{},lambda _:None))
        point.pop('edits')
        self.assertIsNone(cad_debug.reopen(dict(checkpoint=point),d,ctx,{},lambda _:None))

    def test_cancelled_rehearsal_is_not_converted_to_repair_report(self):
        with patch.object(prebuild.execution.runner,'run',side_effect=tc.Cancelled()):
            with self.assertRaises(tc.Cancelled):prebuild.rehearse(design(),{})

    def test_cancelled_resolve_preserves_replay_checkpoint_without_invoke(self):
        saved=[];invoke=Mock(side_effect=AssertionError('No model calls'))
        def watch(_):pass
        watch.repair_checkpoint=lambda point:saved.append(deepcopy(point))
        with patch.object(prebuild,'rehearse',side_effect=tc.Cancelled()):
            with self.assertRaises(tc.Cancelled):
                prebuild.resolve(design(),{'locked':{}},{},watch,invoke,lambda _:None)
        invoke.assert_not_called();self.assertEqual(len(saved),1)
        self.assertIsNotNone(cad_debug.reopen(saved[0],design(),{'locked':{}},{},lambda _:None))

    def test_shared_stagnation_stops_resolve_before_invoke(self):
        d=design();budget=agent_loop.Budget();key=prebuild.geometry_key(d)
        budget.progress.observe('group',key,failure())
        budget.progress.observe('checking',key,failure())
        def watch(_):pass
        watch.budget=budget;invoke=Mock(side_effect=AssertionError('No model calls'))
        with self.assertRaises(tc.NoProgress):
            prebuild.resolve(d,{'locked':{}},{},watch,invoke,lambda _:None,known_issue=failure())
        invoke.assert_not_called()

    def test_cancel_racing_with_worker_done_never_restarts_or_accepts(self):
        runner=execution.Runner();runner.q=Queue();runner.q.put(dict(done=True,ok=True))
        process=Mock();process.poll.return_value=None;process.stdin=io.BytesIO()
        runner.p=process;seen=[]
        def watch(proc):
            if proc is not None:
                seen.append(proc)
                if len(seen)==2:raise tc.Cancelled()
        with self.assertRaises(tc.Cancelled):runner.run(dict(reuse='none'),lambda _:None,watch)
        self.assertEqual(runner.counter,1);self.assertIsNone(runner.p)

    def test_exhausted_budget_cannot_be_reset_by_recovery(self):
        state=agent_loop.Budget().snapshot();state['count']=agent_loop.MAX_ACTIONS
        restored=agent_loop.Budget(state)
        with self.assertRaises(ValueError):restored.spend()
        self.assertEqual(restored.count,agent_loop.MAX_ACTIONS)


class WorkflowControlTests(unittest.TestCase):
    def test_cancel_each_stage_rejects_late_results_and_archive(self):
        for stage in ('modeling','building','exporting','checking'):
            with self.subTest(stage=stage),tempfile.TemporaryDirectory() as tmp,patch.object(wf,'ROOT',Path(tmp)),patch.object(wf,'Thread'),\
                 patch.object(local_work,'begin',return_value=SimpleNamespace(actions=[],directory=Path(tmp)/'desk')),\
                 patch.object(local_work,'archive') as archive:
                p=wf.new();p.update(stage='proposed',draft=wf.entry(design(),{},{}))
                before=deepcopy(p.s['draft']);budget=agent_loop.Budget()
                def work(progress,watch):
                    watch.before_send()
                    watch.repair_checkpoint(dict(checkpoint=dict(edits=[],history=[])))
                    p.action(dict(op='stop',job=p.s['job']))
                    with self.assertRaises(tc.Cancelled):watch.checkpoint({'partial':{}})
                    with self.assertRaises(tc.Cancelled):watch.before_send()
                    with self.assertRaises(tc.Cancelled):watch.announce('restarting_worker')
                    return dict(stage='preview',draft={'design':{'title':'late result'}})
                p.launch(stage,work,dict(op='build'),budget=budget)
                p.run(p.s['job'],work,budget=budget)
                self.assertEqual(p.s['stage'],'failed');self.assertEqual(p.s['job'],'')
                self.assertEqual(p.s['draft'],before);archive.assert_not_called()
                disk=json.loads((p.dir/'project.json').read_text(encoding='utf-8'))
                self.assertEqual(disk['task_checkpoint']['budget']['count'],1)
                self.assertEqual(disk['task_checkpoint']['stage'],stage)

    def test_restart_restores_budget_and_progress_but_not_half_outputs(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(wf,'ROOT',Path(tmp)),patch.object(wf,'Thread'):
            p=wf.new();p.update(stage='proposed',draft=wf.entry(design(),{},{}))
            budget=agent_loop.Budget();budget.spend();budget.spend()
            budget.progress.observe('group','a',failure())
            p.launch('building',lambda *_:None,dict(op='build'),budget=budget)
            interrupted=json.loads((p.dir/'project.json').read_text(encoding='utf-8'))
            reopened=wf.Project(interrupted)
            self.assertEqual(reopened.s['stage'],'failed')
            reopened.launch('building',lambda *_:None,dict(op='build'),resume_control=True)
            self.assertEqual(reopened.control_budget.count,2)
            self.assertEqual(reopened.control_budget.progress.stale,1)
            self.assertFalse(reopened.s['draft']['build'])
            self.assertEqual(reopened.s['stage'],'building')

    def test_changed_conditions_reject_recovery_before_thread_launch(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(wf,'ROOT',Path(tmp)),patch.object(wf,'Thread') as thread:
            p=wf.new();p.update(stage='proposed',draft=wf.entry(design(),{},{}))
            p.launch('building',lambda *_:None,dict(op='build'))
            p.action(dict(op='stop',job=p.s['job']))
            before=deepcopy(p.s);thread.reset_mock()
            with self.assertRaises(ValueError):
                p.launch('building',lambda *_:None,dict(op='build'),resume_control=True,locks={'width':10})
            self.assertEqual(p.s,before);thread.assert_not_called()

    def test_actual_build_entry_resumes_budget_without_provider_access(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(wf,'ROOT',Path(tmp)),patch.object(wf,'Thread'),\
             patch.object(wf.provider_settings,'selected',side_effect=AssertionError('No provider access')):
            p=wf.new();p.update(stage='proposed',draft=wf.entry(design(),{},{}))
            p.action(dict(op='build',revision=p.s['revision'],force=True))
            p.control_budget.spend();p.control_budget.spend()
            p.action(dict(op='stop',job=p.s['job']))
            p.action(dict(op='build',revision=p.s['revision'],force=True))
            self.assertEqual(p.control_budget.count,2)
            self.assertEqual(p.s['task_checkpoint']['budget']['count'],2)


if __name__=='__main__':unittest.main()
