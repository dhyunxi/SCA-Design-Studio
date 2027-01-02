"""Project public state exposes evidence staleness without rewriting user data."""
from copy import deepcopy
from pathlib import Path
import sys,tempfile,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'需求工作台'))
import workflow as wf,visual_evidence as evidence


def design():
    return dict(title='图像依据测试',summary='测试块',questions=[],assumptions=[],requirements=[],
                parameters=[dict(id='width',label='宽',value=10,unit='mm',origin='reference',evidence='10')],
                features=[dict(id='block',label='方块',expr='scad.make_box_rsolid(width,10,10)')],
                checks=[dict(metric='x',target='width')],probes=[],components=[],retained=[])


def setup(project):
    d=design();draft=wf.entry(d,{},{});source=dict(slot=1,attachment_id='a',source_id='s',source_revision=1,sha256='a'*64,role='top')
    claim=dict(id='width',slot=1,kind='explicit_dimension',text='标注宽度',quote='10',region=[0,0,1,1],
               parameters=['width'],features=['block'],components=[])
    receipt=dict(id='request',images=[source])
    draft['trace']=dict(visual_evidence=evidence.assemble([dict(visual_evidence=evidence.capture([claim],receipt))],d,model_id=project.s['id']))
    project.update(stage='proposed',draft=draft,turns=[dict(visual_input={'images':[source]})])


class VisualEvidenceEntryTests(unittest.TestCase):
    def test_diagnostic_observations_visible_with_no_design_or_turns(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(wf,'ROOT',Path(tmp)):
            project=wf.new()
            source=dict(slot=1,attachment_id='image',source_id='source',source_revision=1,sha256='a'*64,role='drawing')
            claim=dict(id='plate',slot=1,kind='visible_shape',text='可见板件',quote='',region=[0,0,1,1],parameters=[],features=[],components=[])
            snap=evidence.capture([claim],dict(id='request',images=[source]))
            bundle=evidence.assemble([dict(visual_evidence=snap)],{},model_id=project.s['id'])
            project.update(inspection=dict(request='描述图片',summary='板件',questions=[],visual_evidence=bundle))
            before=(project.dir/'project.json').read_bytes();public=project.public()
            self.assertEqual(public['visual_evidence']['status'],'linked_unverified')
            self.assertEqual(public['visual_evidence']['review_summary']['counts']['visible_shape'],1)
            self.assertEqual(project.s['turns'],[]);self.assertIsNone(project.s['draft'])
            self.assertEqual((project.dir/'project.json').read_bytes(),before)

    def test_diagnostic_evidence_does_not_rebind_after_model_edit(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(wf,'ROOT',Path(tmp)):
            project=wf.new();setup(project)
            bundle=deepcopy(project.s['draft']['trace']['visual_evidence'])
            project.update(inspection=dict(request='查看图片',summary='观察',questions=[],visual_evidence=bundle))
            draft=deepcopy(project.s['draft']);draft['design']['parameters'][0]['value']=20
            project.update(draft=draft)
            self.assertEqual(project.public()['visual_evidence']['status'],'stale_model')

    def test_public_read_is_unverified_and_does_not_write_project(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(wf,'ROOT',Path(tmp)):
            project=wf.new();setup(project)
            before=(project.dir/'project.json').read_bytes()
            public=project.public()
            self.assertEqual(public['visual_evidence']['status'],'linked_unverified')
            self.assertEqual(public['visual_evidence']['interpretation'],'unverified')
            target=public['visual_evidence']['target_index'][0]
            self.assertEqual((target['kind'],target['id']),('parameters','width'))
            self.assertEqual(target['observations'][0]['status'],'linked_unverified')
            self.assertEqual(target['geometry']['status'],'not_built')
            self.assertIsNone(public['visual_evidence']['build_reference'])
            self.assertEqual((project.dir/'project.json').read_bytes(),before)

    def test_model_or_image_change_invalidates_prior_evidence_in_public(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(wf,'ROOT',Path(tmp)):
            project=wf.new();setup(project)
            draft=deepcopy(project.s['draft']);draft['design']['parameters'][0]['value']=12
            project.update(draft=draft)
            self.assertEqual(project.public()['visual_evidence']['status'],'stale_model')
            self.assertEqual(project.public()['visual_evidence']['target_index'][0]['observations'][0]['status'],'stale_model')
            turns=deepcopy(project.s['turns']);turns[0]['visual_input']['images'][0]['source_revision']=2
            project.update(turns=turns)
            self.assertEqual(project.public()['visual_evidence']['status'],'stale_source')


if __name__=='__main__':unittest.main()
