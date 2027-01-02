"""V2 source/region/target bookkeeping only. No network, credentials or CAD."""
from copy import deepcopy
import importlib.util
from pathlib import Path
import sys,types,unittest,json
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'需求工作台'))
import visual_evidence as evidence


def source(slot=1):
    return dict(slot=slot,attachment_id='image-'+str(slot),source_id='source-'+str(slot),source_revision=1,
                sha256='a'*64,role='top',width=1000,height=800)


def receipt():return dict(id='request-1',images=[source()])


def row():
    return dict(id='hole',slot=1,kind='explicit_dimension',text='图中孔径标注',quote='Ø6',region=[.1,.2,.3,.4],
                parameters=['hole_d'],features=['drill'],components=[])


def design():
    return dict(parameters=[dict(id='hole_d',value=6)],features=[dict(id='drill',expr='hole(hole_d)')],components=[])


def bundle():
    snap=evidence.capture([row()],receipt())
    return evidence.assemble([dict(visual_evidence=snap)],design(),dict(images=[source()]))


class EvidenceTests(unittest.TestCase):
    def test_uncertainty_summary_preserves_claims_and_never_confirms_parameter(self):
        claims=[row(),dict(row(),id='estimated',kind='inference',text='厚度仅为估计',quote=''),
                dict(row(),id='hidden',kind='unknown',text='内部结构未知',region=[],quote='')]
        d=design();snap=evidence.capture(claims,receipt())
        packed=evidence.assemble([dict(visual_evidence=snap)],d)
        before=deepcopy(packed);original=deepcopy(d);result=evidence.view(packed,d)
        self.assertEqual(result['review_summary']['counts'],dict(explicit_dimension=1,visible_shape=0,inference=1,unknown=1))
        self.assertEqual(result['review_summary']['uncertain_rows'],[1,2])
        self.assertEqual(result['review_summary']['interpretation'],'unverified')
        self.assertEqual([result['rows'][i]['kind'] for i in (1,2)],['inference','unknown'])
        self.assertEqual(result['rows'][2]['region'],[])
        self.assertEqual(packed,before);self.assertEqual(d,original)

    def test_stale_uncertainties_remain_visible_with_original_status(self):
        snap=evidence.capture([dict(row(),kind='unknown',region=[],quote='')],receipt())
        d=design();packed=evidence.assemble([dict(visual_evidence=snap)],d)
        result=evidence.view(packed,d,dict(images=[]))
        self.assertEqual(result['review_summary']['uncertain_rows'],[0])
        self.assertEqual(result['rows'][0]['status'],'stale_source')
        empty=evidence.assemble([dict(visual_evidence=evidence.capture([],receipt()))],d)
        self.assertEqual(evidence.view(empty,d)['review_summary']['uncertain_rows'],[])

    def test_reverse_lookup_preserves_request_and_image_for_repeated_observation_ids(self):
        first=evidence.capture([row()],receipt())
        second=evidence.capture([dict(row(),slot=2)],dict(id='request-2',images=[source(2)]))
        d=design();d['parameters'][0]['label']='孔径'
        packed=evidence.assemble([dict(visual_evidence=first),dict(visual_evidence=second)],d,
                                 dict(images=[source(),source(2)]))
        before=deepcopy(packed);result=evidence.view(packed,d)
        target=next(t for t in result['target_index'] if t['kind']=='parameters')
        self.assertEqual(target['label'],'孔径');self.assertTrue(target['present'])
        refs=target['observations']
        self.assertEqual([r['request_id'] for r in refs],['request-1','request-2'])
        self.assertEqual([result['rows'][r['row_index']]['source']['slot'] for r in refs],[1,2])
        self.assertEqual(packed,before)

    def test_reverse_lookup_keeps_missing_targets_and_stale_claims_unverified(self):
        d=design();snap=evidence.capture([dict(row(),features=['missing'])],receipt())
        packed=evidence.assemble([dict(visual_evidence=snap)],d)
        missing=next(t for t in evidence.view(packed,d)['target_index'] if t['kind']=='features')
        self.assertFalse(missing['present'])
        self.assertEqual(missing['observations'][0]['status'],'unresolved_target')
        d['parameters'][0]['value']=8
        stale=evidence.view(packed,d)
        self.assertEqual(stale['target_index'][0]['observations'][0]['status'],'stale_model')
        self.assertEqual(stale['interpretation'],'unverified')

    def test_diagnosis_without_targets_has_no_invented_object_links(self):
        claim=dict(row(),parameters=[],features=[],components=[])
        packed=evidence.assemble([dict(visual_evidence=evidence.capture([claim],receipt()))],{})
        self.assertEqual(evidence.view(packed,{})['target_index'],[])

    def test_region_links_to_actual_receipt_not_model_supplied_source(self):
        claim=row();claim['source_id']='invented'
        result=evidence.capture([claim],receipt())['rows'][0]
        self.assertEqual(result['source']['source_id'],'source-1')
        self.assertEqual(result['coordinate_system'],'normalized_image_top_left')
        self.assertEqual(result['interpretation'],'unverified')

    def test_no_image_cannot_create_visual_claim(self):
        result=evidence.capture([row()],dict(id='text-only',images=[]))
        self.assertFalse(result['rows']);self.assertEqual(result['rejected'][0]['reason'],'no_image_in_request')

    def test_wrong_slot_rejected_without_inventing_an_image(self):
        claim=row();claim['slot']=2
        result=evidence.capture([claim],receipt())
        self.assertEqual(result['rejected'][0]['reason'],'unknown_image_slot')

    def test_out_of_bounds_reversed_nan_and_boolean_regions_rejected(self):
        for region in [[-.1,.1,.3,.4],[.4,.2,.1,.3],[0,0,float('nan'),1],[False,0,1,1]]:
            with self.subTest(region=region):
                claim=row();claim['region']=region
                self.assertFalse(evidence.capture([claim],receipt())['rows'])

    def test_explicit_dimension_needs_quote_and_inference_stays_inference(self):
        claim=row();claim['quote']=''
        self.assertEqual(evidence.capture([claim],receipt())['rejected'][0]['reason'],'missing_dimension_quote')
        claim['kind']='inference'
        self.assertEqual(evidence.capture([claim],receipt())['rows'][0]['kind'],'inference')

    def test_unknown_allows_no_localizable_region(self):
        claim=row();claim.update(kind='unknown',region=[],quote='',parameters=[],features=[])
        self.assertEqual(len(evidence.capture([claim],receipt())['rows']),1)

    def test_duplicate_ids_and_limits_are_explicitly_incomplete(self):
        result=evidence.capture([row(),row()],receipt())
        self.assertEqual(len(result['rows']),1);self.assertEqual(len(result['rejected']),1)

    def test_target_ids_checked_against_final_design(self):
        result=evidence.view(bundle(),dict(parameters=[],features=[],components=[]))
        self.assertEqual(result['rows'][0]['status'],'stale_model')
        bad=evidence.capture([dict(row(),features=['missing'])],receipt())
        packed=evidence.assemble([dict(visual_evidence=bad)],design())
        self.assertEqual(evidence.view(packed,design())['status'],'unresolved_target')

    def test_changed_source_revision_sha_or_role_is_stale(self):
        for changes in [dict(source_revision=2),dict(sha256='b'*64),dict(role='section')]:
            with self.subTest(changes=changes):
                selected=dict(source(),**changes)
                result=evidence.view(bundle(),design(),dict(images=[selected]))
                self.assertEqual(result['status'],'stale_source')

    def test_model_change_invalidates_old_region_conclusion(self):
        changed=design();changed['parameters'][0]['value']=8
        self.assertEqual(evidence.view(bundle(),changed)['status'],'stale_model')

    def test_traceable_is_not_recognized_or_geometrically_verified(self):
        result=evidence.view(bundle(),design())
        self.assertEqual(result['status'],'linked_unverified')
        self.assertEqual(result['interpretation'],'unverified')
        empty=evidence.assemble([dict(visual_evidence=evidence.capture([],receipt()))],design())
        self.assertEqual(evidence.view(empty,design())['status'],'missing_observations')

    def test_projection_does_not_mutate_or_reuse_missing_images(self):
        packed=bundle();before=deepcopy(packed)
        self.assertEqual(evidence.view(packed,design(),{})['status'],'stale_source')
        self.assertEqual(packed,before)

    def test_two_image_slots_keep_separate_role_and_source(self):
        facts=dict(id='multi',images=[source(),dict(source(2),role='section')])
        result=evidence.capture([row(),dict(row(),id='section',slot=2)],facts)
        self.assertEqual([r['source']['role'] for r in result['rows']],['top','section'])
        self.assertNotEqual(result['rows'][0]['source']['source_id'],result['rows'][1]['source']['source_id'])

    def test_same_geometry_cannot_rebind_evidence_to_another_project(self):
        packed=bundle();packed['model_id']='project-a'
        self.assertEqual(evidence.view(packed,design(),model_id='project-b')['status'],'cross_model')
        packed['model_id']=None
        self.assertEqual(evidence.view(packed,design(),model_id='project-b')['status'],'unbound_model')


class SchemaTests(unittest.TestCase):
    def test_schema_can_be_hinted_and_decoded_by_actual_reply_parser(self):
        from proposal_io import schema_hint,decode
        spec=importlib.util.spec_from_file_location('v2_parser_contract',ROOT/'需求工作台/model_contract.py')
        module=importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules,{'capabilities':types.SimpleNamespace(),'criteria':types.SimpleNamespace(KINDS={})}):
            spec.loader.exec_module(module)
        schema_hint(module.schema_for(dict(visual_input={'images':[source()]})))
        result,_=decode(json.dumps({'visual_evidence':[row()]}),module.obj(visual_evidence=module.VISUAL_EVIDENCE))
        self.assertEqual(result['visual_evidence'][0]['slot'],1)

    def test_only_actual_visual_design_requests_add_schema_without_changing_base(self):
        spec=importlib.util.spec_from_file_location('v2_test_contract',ROOT/'需求工作台/model_contract.py')
        module=importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules,{'capabilities':types.SimpleNamespace(),'criteria':types.SimpleNamespace(KINDS={})}):
            spec.loader.exec_module(module)
        for task in (None,'blueprint','segment','edit_features'):
            data=dict(task=task,visual_input={'images':[source()]})
            self.assertIn('visual_evidence',module.schema_for(data)['required'])
        for data in [{},dict(visual_input={'images':[]}),dict(task='repair_structure',visual_input={'images':[source()]}),
                     dict(task='project_work',visual_input={'images':[source()]})]:
            self.assertNotIn('visual_evidence',module.schema_for(data)['properties'])
        self.assertNotIn('visual_evidence',module.SCHEMA['properties'])

    def test_workspace_prompt_keeps_visual_rules(self):
        spec=importlib.util.spec_from_file_location('v2_prompt_contract',ROOT/'需求工作台/model_contract.py')
        module=importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules,{'capabilities':types.SimpleNamespace(),'criteria':types.SimpleNamespace(KINDS={})}):
            spec.loader.exec_module(module)
        module._body=lambda _: 'proposal'
        with patch.dict(sys.modules,{'design_kit.local_work':types.SimpleNamespace(GUIDE='workspace tools')}):
            prompt=module.prompt(dict(workspace={'files':[]},visual_input={'images':[source()]}))
        self.assertIn(evidence.GUIDE,prompt);self.assertIn('workspace tools',prompt)


if __name__=='__main__':unittest.main()
