"""Version guards at workflow edit and shared export entry points. No model calls."""
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
import sys,tempfile,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'需求工作台'))
from design_kit import model_state as ms
import workflow as wf

def entry(number=1):
    d=dict(title='引用测试',questions=[],parameters=[dict(id='width',label='宽',value=10,unit='mm')],
           features=[dict(id='block',expr='scad.make_box_rsolid(width,10,10)')],components=[],
           checks=[dict(metric='x',target='width')],probes=[])
    return dict(design=d,build='saved-'+str(number),number=number,hashes={'model.step':'step','model.py':'source'},
                report=dict(valid=True,sha256='step',pair={'ok':True,'source':'source'},criteria={'required':{'state':'pass'}}))

class ReferenceEntryTests(unittest.TestCase):
    def test_edit_current_and_legacy_tokens(self):
        s=dict(id='project',revision=1,history=[],draft=entry())
        self.assertEqual(ms.validate_edit(s,dict(model_reference=ms.reference(s)))['build'],'saved-1')
        self.assertIsNone(ms.validate_edit(s,dict(revision=1)))

    def test_edit_rejects_new_build_even_with_same_design(self):
        s=dict(id='project',revision=1,history=[],draft=entry());token=ms.reference(s)
        s['draft']['build']='rebuilt'
        with self.assertRaises(ValueError):ms.validate_edit(s,dict(model_reference=token))

    def test_workflow_rejects_before_provider_or_state_change(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(wf,'ROOT',Path(tmp)):
            p=wf.new()
            try:
                before=deepcopy(p.s);disk=(p.dir/'project.json').read_bytes()
                token=dict(ms.reference(p.s),model_id='other')
                with patch.object(wf.provider_settings,'selected',side_effect=AssertionError('provider accessed')):
                    with self.assertRaises(ValueError):p.action(dict(op='generate',text='test',revision=p.s['revision'],model_reference=token))
                self.assertEqual(p.s,before)
                self.assertEqual((p.dir/'project.json').read_bytes(),disk)
                p.action(dict(op='discard',revision=p.s['revision'],model_reference=ms.reference(p.s)))
            finally:wf.projects.pop(p.s['id'],None)

    def test_historical_export_validates_target_not_current(self):
        saved=entry();new=entry(2);new['design']['parameters'][0]['value']=12
        s=dict(id='project',revision=5,history=[saved],draft=new);p=SimpleNamespace(s=s,dir=Path('.'))
        request=dict(build=saved['build'],number=1,model_reference=ms.reference(s,saved))
        with patch.object(wf,'verify_files') as verified:
            self.assertIs(wf.export_entry(p,request),saved)
            verified.assert_called_once_with(p.dir/saved['build'],saved)
        request['model_reference']=ms.reference(s)
        with patch.object(wf,'verify_files') as verified,self.assertRaises(ValueError):wf.export_entry(p,request)
        verified.assert_not_called()

    def test_cross_project_and_malformed_tokens_fail_export(self):
        saved=entry();s=dict(id='project',revision=1,history=[saved],draft=None);p=SimpleNamespace(s=s,dir=Path('.'))
        for token in [None,{},dict(ms.reference(s,saved),model_id='other')]:
            with self.subTest(token=token),patch.object(wf,'verify_files') as verified,self.assertRaises(ValueError):
                wf.export_entry(p,dict(build=saved['build'],number=1,model_reference=token))
            verified.assert_not_called()

    def test_legacy_export_still_verifies_files(self):
        saved=entry();p=SimpleNamespace(s=dict(id='project',history=[saved],draft=None),dir=Path('.'))
        with patch.object(wf,'verify_files') as verified:
            wf.export_entry(p,dict(build=saved['build'],number=1))
            verified.assert_called_once()

    def test_feature_reference_cannot_target_another_instance(self):
        s=dict(id='project',revision=1,history=[],draft=entry())
        token=dict(ms.reference(s),occurrence_id='missing',feature_id='block')
        with self.assertRaises(ValueError):ms.validate_edit(s,dict(model_reference=token))

if __name__=='__main__':unittest.main()
