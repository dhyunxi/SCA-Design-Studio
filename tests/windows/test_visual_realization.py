"""Image claims resolve to current construction identities, without model calls."""
from copy import deepcopy
from pathlib import Path
import sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'需求工作台'))
import visual_evidence as ve
from design_kit import model_state as ms


def design():
    return dict(title='依据关联夹具',questions=[],parameters=[dict(id='width',label='宽',value=10,unit='mm')],
                features=[dict(id='block',expr='scad.make_box_rsolid(width,10,10)')],
                components=[],checks=[dict(metric='x',target='width')],probes=[])


def entry(d):
    return dict(design=d,build='build-a',hashes={'model.step':'step','model.py':'source'},
                report=dict(valid=True,sha256='step',pair=dict(ok=True,source='source'),
                            criteria=dict(required=dict(state='pass'))))


def evidence(d,**changes):
    source=dict(slot=1,attachment_id='a',source_id='s',source_revision=1,sha256='a'*64,role='drawing')
    row=dict(id='width',slot=1,kind='explicit_dimension',text='标注宽度',quote='10',region=[0,0,1,1],
             parameters=['width'],features=['block'],components=[])
    row.update(changes)
    snap=ve.capture([row],dict(id='request',images=[source]))
    return ve.assemble([dict(visual_evidence=snap)],d,model_id='project')


def project(d,current=None):
    return ms.project(dict(id='project',revision=1,history=[],draft=current or entry(d)))


class RealizationTests(unittest.TestCase):
    def test_current_source_and_step_reference_does_not_verify_visual_claim(self):
        d=design();bundle=evidence(d);before=deepcopy(bundle)
        result=ve.realization(ve.view(bundle,d),project(d),ms.artifact(entry(d)))
        self.assertEqual(result['build_reference']['step_sha256'],'step')
        self.assertEqual(result['build_reference']['source_sha256'],'source')
        for target in result['target_index']:
            self.assertEqual(target['geometry']['status'],'recorded_build')
            self.assertEqual(target['geometry']['occurrence_ids'],['studio-part'])
            self.assertEqual(target['geometry']['interpretation'],'unverified')
        self.assertEqual(bundle,before)

    def test_shared_feature_maps_both_instances_but_component_targets_one(self):
        d=design();d['components']=[dict(id=k,label=k,body='block',parent='',position=[x,'0','0'],axis='fixed',travel='0')
                                   for k,x in [('left','0'),('right','20')]]
        bundle=evidence(d,components=['right'])
        result=ve.realization(ve.view(bundle,d),project(d),ms.artifact(entry(d)))
        by_kind={t['kind']:t['geometry'] for t in result['target_index']}
        self.assertEqual(set(by_kind['features']['occurrence_ids']),{'left','right'})
        self.assertEqual(by_kind['components']['occurrence_ids'],['right'])

    def test_unbuilt_current_design_never_inherits_old_successful_build(self):
        old=entry(design());d=design();d['parameters'][0]['value']=12
        current=dict(design=d,build='',report=None,hashes={})
        snapshot=ms.project(dict(id='project',revision=2,history=[old],draft=current))
        self.assertEqual(snapshot['last_successful']['build'],'build-a')
        result=ve.realization(ve.view(evidence(d),d),snapshot,ms.artifact(current))
        self.assertIsNone(result['build_reference'])
        self.assertEqual(result['target_index'][0]['geometry']['status'],'not_built')

    def test_old_model_and_changed_image_keep_evidence_stale(self):
        d=design();bundle=evidence(d)
        for mode in ('model','image','project'):
            changed=deepcopy(d)
            if mode=='model':changed['parameters'][0]['value']=12
            observed=ve.view(bundle,changed,dict(images=[]) if mode=='image' else None,
                             model_id='other' if mode=='project' else 'project')
            result=ve.realization(observed,project(changed),ms.artifact(entry(changed)))
            self.assertEqual(result['target_index'][0]['geometry']['status'],'stale_evidence')

    def test_missing_target_or_invalid_build_pair_cannot_be_built_claim(self):
        d=design();bad=entry(d);bad['report']['pair']['source']='wrong'
        result=ve.realization(ve.view(evidence(d),d),project(d),ms.artifact(bad))
        self.assertIsNone(result['build_reference'])
        self.assertEqual(result['target_index'][0]['geometry']['status'],'not_built')
        result=ve.realization(ve.view(evidence(d,features=['missing']),d),project(d),ms.artifact(entry(d)))
        self.assertTrue(all(t['geometry']['status']=='stale_evidence' for t in result['target_index']))

    def test_inference_does_not_become_a_measured_dimension_after_build(self):
        d=design();bundle=evidence(d,kind='inference',quote='')
        result=ve.realization(ve.view(bundle,d),project(d),ms.artifact(entry(d)))
        self.assertEqual(result['review_summary']['counts']['inference'],1)
        self.assertEqual(result['interpretation'],'unverified')


if __name__=='__main__':unittest.main()
