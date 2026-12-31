"""Shared state projection and version/reference checks. No model calls."""
from copy import deepcopy
from pathlib import Path
import json,sys,tempfile,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'需求工作台'))
from design_kit import model_state as ms


def design():
    return dict(title='参数测试',questions=[],parameters=[dict(id='width',label='宽',value=10,unit='mm',origin='derived')],
                features=[dict(id='block',expr='scad.make_box_rsolid(width,10,10)')],components=[],
                checks=[dict(metric='x',target='width')],probes=[],
                readouts=[dict(id='double_width',target='2*width',label='两倍宽',unit='mm')])

def success():
    return dict(design=design(),build='build-a',hashes={'model.step':'step-sha','model.py':'source-sha'},
                report=dict(valid=True,sha256='step-sha',pair={'ok':True,'source':'source-sha'},
                            criteria={'required':{'state':'pass'}}))


class ModelStateTests(unittest.TestCase):
    def state(self):return dict(id='test-model',revision=3,draft=success(),history=[])

    def test_projection_uses_existing_identity_without_mutation(self):
        state=self.state();before=deepcopy(state)
        result=ms.project(state)
        self.assertEqual(result['model_id'],state['id'])
        self.assertEqual(result['project_revision'],3)
        self.assertEqual(result['revision'],ms.requirement_state.revision(state['draft']['design']))
        self.assertEqual(state,before)
        self.assertFalse(result['issues'])

    def test_literal_driver_origin_is_not_a_formula(self):
        result=ms.project(self.state())
        driver,readout=result['parameters']
        self.assertEqual(driver['role'],'driver')
        self.assertTrue(driver['editable'])
        self.assertEqual(readout['value'],20)
        self.assertFalse(readout['editable'])
        self.assertEqual(readout['inputs'],['width'])

    def test_failed_candidate_keeps_last_successful_revision(self):
        state=self.state();previous=ms.project(state)
        state['model_state']=previous
        state['draft']['design']['parameters'][0]['value']=12
        state['draft']['build']='';state['draft']['report']=None
        current=ms.project(state)
        self.assertNotEqual(current['revision'],previous['revision'])
        self.assertEqual(current['last_successful'],previous['last_successful'])
        self.assertEqual(current['parameters'][1]['value'],24)

    def test_inconsistent_or_failed_checks_never_promote_success(self):
        for change in ['digest','checks']:
            with self.subTest(change=change):
                state=self.state()
                if change=='digest':state['draft']['report']['sha256']='wrong'
                else:state['draft']['report']['criteria']['required']['state']='fail'
                self.assertIsNone(ms.project(state)['last_successful'])

    def test_stale_unknown_and_cross_project_references_fail(self):
        snapshot=ms.project(self.state())
        ref=dict(model_id=snapshot['model_id'],revision=snapshot['revision'],occurrence_id='studio-part',feature_id='block')
        self.assertEqual(ms.resolve(snapshot,ref)['body_id'],'studio-part')
        for key,value in [('model_id','other'),('revision','old'),('occurrence_id','missing'),('feature_id','missing')]:
            with self.subTest(key=key),self.assertRaises(ValueError):ms.resolve(snapshot,dict(ref,**{key:value}))

    def test_duplicate_driver_readout_is_reported(self):
        state=self.state();state['draft']['design']['readouts'][0]['id']='width'
        self.assertTrue(ms.project(state)['issues'])

    def test_empty_project_public_projection_does_not_write(self):
        import workflow as wf
        with tempfile.TemporaryDirectory() as tmp,patch.object(wf,'ROOT',Path(tmp)):
            project=wf.new()
            try:
                path=project.dir/'project.json';before=path.read_bytes()
                public=project.public()
                self.assertEqual(public['model_state']['model_id'],project.s['id'])
                self.assertIsNone(public['model_state']['revision'])
                self.assertEqual(path.read_bytes(),before)
            finally:wf.projects.pop(project.s['id'],None)


if __name__=='__main__':unittest.main()
