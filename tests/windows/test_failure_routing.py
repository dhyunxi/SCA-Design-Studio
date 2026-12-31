"""Failure-layer routing tests. No provider configuration or model calls."""
from pathlib import Path
import sys,unittest
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'需求工作台'))
from design_kit import failure_state as fs
import execution,prebuild,variants,agent_loop


def design():
    return dict(title='故障路由测试',questions=[],assumptions=[],requirements=[],
                parameters=[dict(id='width',label='宽',value=10,unit='mm',origin='request',evidence='宽10mm')],
                features=[dict(id='block',label='方块',expr='scad.make_box_rsolid(width,10,10)')],
                checks=[dict(metric='x',target='width')],probes=[],components=[],retained=[])


class FailureRoutingTests(unittest.TestCase):
    def test_runtime_types_never_allow_model_geometry_repair(self):
        for kind,category in [('ModuleNotFoundError','environment'),('FileNotFoundError','environment'),
                              ('PermissionError','access'),('timeout','timeout'),('interrupted','execution'),
                              ('CancelledError','cancelled'),('UncertainGeometry','validation')]:
            with self.subTest(kind=kind):
                result=fs.classify(kind,'building')
                self.assertEqual(result['category'],category)
                self.assertFalse(result['model_repair_allowed'])

    def test_geometric_and_protected_failures_remain_distinct(self):
        self.assertTrue(fs.classify('FeatureFailure',detail={'code':'construction'})['model_repair_allowed'])
        self.assertTrue(fs.classify('Clash',detail={'code':'collision'})['model_repair_allowed'])
        self.assertTrue(fs.classify('PreflightError')['model_repair_allowed'])
        self.assertFalse(fs.classify('protected')['model_repair_allowed'])
        self.assertEqual(fs.classify('RuntimeError')['category'],'unknown')

    def test_contract_does_not_copy_exception_text(self):
        error=ModuleNotFoundError('PRIVATE SENTINEL')
        self.assertNotIn('PRIVATE SENTINEL',str(fs.exception(error)))

    def test_worker_type_survives_rehearsal_and_workflow_explanation(self):
        error=execution.BuildFailure('building','test missing dependency','ModuleNotFoundError')
        with patch.object(execution.runner,'run',side_effect=error):
            result=prebuild.rehearse(design(),{})
        self.assertEqual(result['error_kind'],'ModuleNotFoundError')
        self.assertEqual(result['failure']['category'],'environment')
        self.assertEqual(result['failure']['stage'],'building')
        issue=variants.explain_failure(error,'checking')
        self.assertEqual(issue['code'],'runtime')
        self.assertEqual(issue['failure']['category'],'environment')

    def test_environment_result_stops_before_any_invoke(self):
        invoked=[]
        def invoke(*args):
            invoked.append(True)
            raise AssertionError('model should not be invoked')
        raw=dict(ok=False,kind='ModuleNotFoundError',error='missing test dependency')
        watch=lambda p:None
        _,run,calls=prebuild.resolve(design(),dict(request='宽10mm的方块',mode='revise',locked={}),{},watch,invoke,
                                    lambda d:None,known_issue=raw)
        self.assertFalse(run['success'])
        self.assertEqual(run['requests'],0)
        self.assertFalse(invoked)
        self.assertFalse(calls)
        self.assertEqual(prebuild.failure(run).failure['category'],'environment')

    def test_changed_observation_does_not_keep_passed_route(self):
        result=dict(ok=True)
        result['failure']=fs.report(result)
        result.update(ok=False,kind='control')
        self.assertEqual(fs.report(result)['category'],'geometry')

    def test_typed_route_overrides_legacy_timeout_text(self):
        watch=SimpleNamespace(point=True,budget=SimpleNamespace(count=0))
        check=dict(kind='BuildFailure',error='依赖文件名含超时')
        run=dict(success=False,attempts=[dict(check=check)])
        with patch.object(agent_loop,'fresh',return_value=True):
            check['failure']=fs.classify('FileNotFoundError')
            self.assertFalse(agent_loop.alternate_on_timeout(run,{},watch,[]))
            check.update(error='no localized timeout text',failure=fs.classify('timeout'))
            self.assertTrue(agent_loop.alternate_on_timeout(run,{},watch,[]))
            check.pop('failure');check['error']='旧记录超时'
            self.assertTrue(agent_loop.alternate_on_timeout(run,{},watch,[]))


if __name__=='__main__':unittest.main()
