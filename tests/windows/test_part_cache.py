"""Definition dependency/integrity planning regressions. No model calls."""
from copy import deepcopy
import json,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'需求工作台'))
from design_kit import part_cache as pc


class PartCacheTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name);self.old=root/'old';self.new=root/'new'
        self.old.mkdir();self.new.mkdir()
        self.d=dict(parameters=[dict(id='width',value=10),dict(id='offset',value=20)],
                    features=[dict(id='block',expr='scad.make_box_rsolid(width,10,10)')],
                    components=[dict(id='a',label='A',body='block',parent='',position=['0','0','0'],axis='fixed',travel='0'),
                                dict(id='b',label='B',body='block',parent='a',position=['offset','0','0'],axis='fixed',travel='0')])
        (self.old/'unit0.py').write_text('source',encoding='utf-8')
        (self.new/'unit0.py').write_text('source',encoding='utf-8')
        initial=pc.plan(self.d,self.old)
        (self.old/'model.scadpkg').write_bytes(b'planning-only-package')
        (self.old/'verification.json').write_text(json.dumps({'execution':{'part_cache':initial}}),encoding='utf-8')
        self.meta=dict(sdk=pc.environment()['sdk'],hashes={f.name:pc.digest(f) for f in self.old.iterdir()})

    def plan(self,d=None,force=False):
        return pc.plan(d or self.d,self.new,[(self.old,self.meta)],force)['entries'][0]

    def test_same_definition_reused_once_for_multiple_occurrences(self):
        result=self.plan()
        self.assertEqual(result['reason'],'verified_definition')
        self.assertEqual(pc.digest(result['package']),self.meta['hashes']['model.scadpkg'])
        self.assertEqual(len(pc.plan(self.d,self.new)['entries']),1)

    def test_changed_dependent_input_invalidates(self):
        changed=deepcopy(self.d);changed['parameters'][0]['value']=12
        row=self.plan(changed)
        self.assertNotIn('package',row)
        self.assertIn('inputs_changed',row['invalidations'][0]['reasons'])

    def test_changed_source_invalidates(self):
        (self.new/'unit0.py').write_text('changed',encoding='utf-8')
        row=self.plan()
        self.assertIn('source_sha256_changed',row['invalidations'][0]['reasons'])

    def test_environment_and_force_invalidate(self):
        from unittest.mock import patch
        env=pc.environment();env['python']='different'
        with patch.object(pc,'environment',return_value=env):
            self.assertIn('environment_changed',self.plan()['invalidations'][0]['reasons'])
        self.assertEqual(self.plan(force=True)['reason'],'forced_rebuild')

    def test_tampered_report_or_package_not_selected(self):
        (self.old/'verification.json').write_text('{}',encoding='utf-8')
        self.assertNotIn('package',self.plan())
        self.meta['hashes']['verification.json']=pc.digest(self.old/'verification.json')
        (self.old/'model.scadpkg').write_bytes(b'changed')
        self.assertNotIn('package',self.plan())

    def test_no_references_means_no_cross_project_lookup(self):
        self.assertNotIn('package',pc.plan(self.d,self.new)['entries'][0])


if __name__=='__main__':unittest.main()
