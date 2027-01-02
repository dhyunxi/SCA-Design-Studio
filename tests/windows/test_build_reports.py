"""Source/cache decision regressions; no model calls and no user design access."""
import sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'需求工作台'))
import execution as ex


class BuildReportTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.old=self.root/'old';self.old.mkdir()
        self.new=self.root/'new';self.new.mkdir()
        for name in ['model.py','unit0.py','model.scadpkg','model.step','verification.json']:
            (self.old/name).write_text(name,encoding='utf-8')
            (self.new/name).write_text(name,encoding='utf-8')
        self.meta=dict(sdk=ex.SDK,pair_ok=True,hashes={f.name:ex.digest(f) for f in self.old.iterdir()})
        self.design=dict(parameters=[dict(id='width',value=10),dict(id='offset',value=20)],
                         features=[dict(id='block',expr='scad.make_box_rsolid(width,10,10)')],
                         components=[dict(id='a',label='A',body='block',parent='',position=['0','0','0'],axis='fixed',travel='0'),
                                     dict(id='b',label='B',body='block',parent='a',position=['offset','0','0'],axis='fixed',travel='0')])

    def select(self,force=False):
        decision={};mode,ref=ex.reuse(self.new,[(self.old,self.meta)],force,decision)
        return mode,ref,decision

    def test_whole_model_hit_keeps_distinct_occurrences(self):
        mode,ref,decision=self.select()
        self.assertEqual(mode,'step')
        report=ex.build_report(self.design,self.new,mode,ref,decision)
        self.assertEqual(report['cache_granularity'],'whole_model')
        self.assertEqual(len(report['definitions']),1)
        self.assertEqual([o['id'] for o in report['occurrences']],['a','b'])
        self.assertEqual(report['occurrences'][1]['position_inputs'],['offset'])
        self.assertEqual(report['definitions'][0]['geometry_inputs'],['width'])
        self.assertEqual(report['definitions'][0]['action'],'included_in_reused_assembly')

    def test_changed_source_and_sdk_explain_rebuild(self):
        (self.new/'model.py').write_text('changed',encoding='utf-8')
        mode,_,decision=self.select()
        self.assertEqual(mode,'none')
        self.assertEqual(decision['candidates'][0]['reason'],'source_changed')
        self.meta['sdk']='different'
        _,_,decision=self.select()
        self.assertEqual(decision['candidates'][0]['reason'],'sdk_changed')

    def test_corrupt_package_is_never_reused(self):
        (self.old/'model.scadpkg').write_text('tampered',encoding='utf-8')
        mode,_,decision=self.select()
        self.assertEqual(mode,'none')
        self.assertEqual(decision['candidates'][0]['reason'],'package_integrity_failed')

    def test_missing_step_falls_back_to_package(self):
        (self.old/'model.step').unlink()
        mode,_,decision=self.select()
        self.assertEqual(mode,'package')
        self.assertEqual(decision['reason'],'verified_package_needs_export')

    def test_force_and_worker_restart_report_full_build(self):
        mode,ref,decision=self.select(force=True)
        self.assertEqual(decision['reason'],'forced_rebuild')
        report=ex.build_report(self.design,self.new,mode,ref,decision)
        self.assertEqual(report['definitions'][0]['action'],'included_in_full_build')
        mode,ref,decision=self.select()
        report=ex.build_report(self.design,self.new,mode,ref,decision,restarted=True)
        self.assertEqual(report['mode'],'none')
        self.assertIsNone(report['from_build'])
        self.assertEqual(report['reason'],'worker_restart_requires_full_build')

    def test_single_part_report_is_conservative(self):
        report=ex.build_report(dict(parameters=self.design['parameters']),self.new,'none',None,
                               dict(reason='no_verified_reference',candidates=[]))
        self.assertEqual(report['definitions'][0]['geometry_inputs'],['offset','width'])
        self.assertEqual(len(report['occurrences']),1)


if __name__=='__main__':unittest.main()
