"""M1 semantics without model requests or a CAD SDK. No geometry claims are made."""
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / '需求工作台'
sys.path.insert(0, str(APP))
import commitments
import proposal_io
import requirement_state as state


def design():
    return dict(title='定位板', requirements=[], assumptions=[], questions=[], clarifications=[],
                parameters=[dict(id='pitch', label='X向孔距', value=80, unit='mm')],
                features=[dict(id='plate', label='底板', expr='box(0,0,0,pitch,80,12)')],
                components=[], checks=[dict(metric='x', target='pitch')],
                probes=[dict(label='槽底完整', kind='keep_box', axis='Z', values=['0'] * 6, option='')])


def context(request='', **extra):
    return dict(request=request, mode='revise', goal='model', protections={}, **extra)


def note(text, origin='request', **extra):
    return dict(id='support', text=text, origin=origin, quote=text,
                parts=['plate'], parameters=['pitch'], checks=['metric/x'], **extra)


def obligation(origin='request', key='old', value=80, op='eq'):
    return dict(id=key, origin=origin, text='X向孔距必须等于80mm', op=op, value=value,
                binding=dict(key='parameter/pitch', kind='parameter', subject='pitch', label='X向孔距', unit='mm'))


def isolated_module(name, file, dependencies):
    spec = importlib.util.spec_from_file_location(name, APP / file)
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, dependencies):
        spec.loader.exec_module(module)
    return module


class RequirementTests(unittest.TestCase):
    def test_t1_explicit_missing_fact_then_answer(self):
        protocol = json.loads((ROOT / 'tests/prod_verification/cases.json').read_text())
        turns = protocol['cases'][0]['turns']
        ctx = context(turns[0]['text'])
        gate = state.clarification(ctx)
        self.assertEqual(gate['clarifications'][0]['subject'], 'X向孔距')
        self.assertFalse(gate['features'])
        answered = context(turns[1]['text'], open_brief=dict(request=turns[0]['text']))
        self.assertIsNone(state.clarification(answered))

    def test_no_questionnaire_for_estimated_dimensions_or_diagnosis(self):
        self.assertIsNone(state.clarification(context('做一个阅读架，日常尺寸你来定。')))
        ctx = context('安装接口尚未提供，请分析需要哪些资料。')
        ctx['mode'] = 'diagnose'
        self.assertIsNone(state.clarification(ctx))

    def test_angle_adjustment_suggests_retention_as_assumption(self):
        hints = state.assumption_hints(context('做一个角度能调的阅读架'))
        self.assertEqual(hints[0]['origin'], 'assumption')
        self.assertIn('保持', hints[0]['text'])
        self.assertEqual(hints[0]['verification'], 'unverified')
        self.assertEqual(state.assumption_hints(context('只看外形，做可调角度阅读架')), [])
        self.assertEqual(state.assumption_hints(context('不需要可调角度，做固定阅读架')), [])

    def test_use_case_hint_is_persisted_even_if_model_omits_notes(self):
        d = design()
        state.sync(d, context('做一个角度能调的阅读架'))
        row = d['requirement_state']['functions'][0]
        self.assertEqual(row['origin'], 'assumption')
        self.assertIn('保持', row['text'])
        self.assertEqual(row['parts'], [])
        self.assertTrue(row['source']['id'].startswith('request:'))

    def test_literal_function_withdrawal_is_not_restored_from_omitted_history(self):
        d = design()
        d['requirements'] = ['保留四个孔']
        state.sync(d, context('保留四个孔'))
        state.sync(d, context('撤销“保留四个孔”这个要求'))
        state.sync(d)
        ctx = state.context(context(pending=d))
        self.assertEqual(ctx['functions'], [])
        self.assertEqual(len(ctx['superseded_functions']), 1)

    def test_grounded_function_update_can_retire_inferred_goal(self):
        d = design()
        state.sync(d, context('做一个角度能调的阅读架'))
        key = d['requirement_state']['functions'][0]['id']
        request = '改成固定角度，取消角度调整功能。'
        d['function_updates'] = [dict(id=key, quote='取消角度调整功能')]
        state.sync(d, context(request))
        self.assertEqual(d['requirement_state']['functions'][0]['status'], 'superseded')
        state.sync(d)
        self.assertEqual(state.context(context(pending=d))['functions'], [])

    def test_negative_requirement_and_double_negation_remain_active(self):
        d = design()
        d['requirements'] = ['不要增加孔']
        state.sync(d, context('不要增加孔'))
        state.sync(d)
        self.assertEqual(d['requirement_state']['functions'][0]['status'], 'active')
        other = design()
        state.sync(other, context('做一个角度能调的阅读架'))
        key = other['requirement_state']['functions'][0]['id']
        request = '不需要取消角度调整功能。'
        other['function_updates'] = [dict(id=key, quote=request)]
        state.sync(other, context(request))
        self.assertEqual(other['requirement_state']['functions'][0]['status'], 'active')

    def test_ungrounded_function_update_cannot_remove_protected_condition(self):
        text = obligation()['text']
        for request in ('改大一点。', '如果取消X向孔距要求会怎样？', '取消X向孔距要求。'):
            d = design()
            d['function_notes'] = [note(text)]
            state.sync(d, context(text), rules=dict(obligations=[obligation()]))
            d['function_updates'] = [dict(id='support', quote=request)]
            state.sync(d, context(request), rules=dict(obligations=[obligation()]))
            self.assertEqual(d['requirement_state']['functions'][0]['status'], 'active')
            self.assertTrue(d['requirement_state']['rejected_updates'])

    def test_inference_cannot_claim_user_origin_or_model_pass(self):
        d = design()
        d['function_notes'] = [dict(note('调整后能固定'), verification={'state': 'pass'})]
        state.sync(d, context('做一个阅读架'))
        row = d['requirement_state']['functions'][0]
        self.assertEqual(row['origin'], 'assumption')
        self.assertEqual(row['verification']['state'], 'unverified')
        self.assertEqual(row['source'], {})
        self.assertNotIn('function_notes', d)

    def test_literal_request_and_document_have_distinct_sources(self):
        d = design()
        d['function_notes'] = [note('保留四个孔'), dict(note('槽底厚7mm', 'reference'), id='floor')]
        state.sync(d, context('保留四个孔', document='图纸说明：槽底厚7mm。'))
        rows = d['requirement_state']['functions']
        self.assertEqual([r['origin'] for r in rows], ['request', 'reference'])
        self.assertNotEqual(rows[0]['source']['id'], rows[1]['source']['id'])

    def test_paraphrase_with_literal_quote_is_still_an_inference(self):
        d = design()
        row = note('可以承重100公斤')
        row['quote'] = '做一张椅子'
        d['function_notes'] = [row]
        state.sync(d, context('做一张椅子'))
        self.assertEqual(d['requirement_state']['functions'][0]['origin'], 'assumption')

    def test_omission_does_not_erase_existing_intent_or_mutate_prior(self):
        before = design()
        before['function_notes'] = [note('保留四个孔')]
        state.sync(before, context('保留四个孔'))
        frozen = deepcopy(before)
        after = design()
        state.sync(after, context('改大一点', pending=before))
        self.assertEqual(after['requirement_state']['functions'][0]['origin'], 'request')
        self.assertEqual(before, frozen)

    def test_model_id_cannot_overwrite_previous_literal_condition(self):
        before = design()
        before['function_notes'] = [note('保留四个孔')]
        state.sync(before, context('保留四个孔'))
        after = design()
        after['function_notes'] = [note('只留一个孔', 'assumption')]
        state.sync(after, context('改大一点', pending=before))
        self.assertEqual(len(after['requirement_state']['functions']), 2)
        self.assertEqual(after['requirement_state']['functions'][0]['text'], '保留四个孔')

    def test_unresolved_links_are_not_fabricated_as_geometry(self):
        d = design()
        row = note('保留四个孔')
        row['parts'] = ['missing_part']
        d['function_notes'] = [row]
        state.sync(d, context('保留四个孔'))
        self.assertEqual(d['requirement_state']['functions'][0]['unresolved_links']['parts'], ['missing_part'])

    def test_observations_are_versioned_but_do_not_certify_function(self):
        d = design()
        d['function_notes'] = [note('承托物体', 'assumption')]
        state.sync(d)
        report = dict(sha256='step-a', expected={'x': 80}, actual={'x': 80})
        state.observe(d, report, 'build-a', {'model.step': 'step-a'})
        row = d['requirement_state']['functions'][0]
        self.assertEqual(row['verification']['state'], 'unverified')
        self.assertEqual(row['verification']['geometry_checks'][0]['state'], 'pass')
        before = deepcopy(d)
        d['parameters'][0]['value'] = 100
        state.sync(d, context(pending=before))
        row = d['requirement_state']['functions'][0]
        self.assertEqual(row['verification']['state'], 'stale')
        self.assertEqual(row['verification']['geometry_checks'], [])
        self.assertEqual(d['requirement_state']['impact']['parameters'], ['pitch'])
        state.sync(d)
        self.assertEqual(row['verification']['state'], 'stale')

    def test_mismatched_step_does_not_attach_measurements(self):
        d = design()
        d['function_notes'] = [note('保留四个孔')]
        state.sync(d, context('保留四个孔'))
        state.observe(d, dict(sha256='old', actual={'x': 80}, expected={'x': 80}), 'new', {'model.step': 'new'})
        self.assertEqual(d['requirement_state']['functions'][0]['verification']['geometry_checks'], [])

    def test_constraints_remain_authoritative_and_survive_observation(self):
        d = design()
        rules = dict(obligations=[obligation()])
        state.sync(d, rules=rules)
        state.observe(d, dict(sha256='a'), 'build', {'model.step': 'a'})
        self.assertEqual(d['requirement_state']['constraints'][0]['id'], 'old')
        self.assertEqual(rules, dict(obligations=[obligation()]))

    def test_legacy_design_can_be_loaded_without_automatic_confirmation(self):
        d = design()
        d['requirements'] = ['足够舒适']
        state.sync(d)
        row = d['requirement_state']['functions'][0]
        self.assertEqual(row['origin'], 'assumption')
        self.assertEqual(row['verification']['state'], 'unverified')

    def test_retired_condition_only_appears_in_history_context(self):
        text = obligation()['text']
        d = design()
        d['function_notes'] = [note(text)]
        state.sync(d, context(text))
        rules = dict(obligations=[obligation()])
        commitments.extract(d, '旧X孔距80明确作废。其他要求不变。', rules, 'turn-2')
        state.sync(d, rules=rules)
        # context.protections must be the actual active authority.
        ctx = state.context(dict(context(pending=d), protections=rules))
        self.assertEqual(ctx['functions'], [])
        self.assertEqual(ctx['superseded_functions'][0]['status'], 'superseded')


class CommitmentTests(unittest.TestCase):
    def test_t1_withdrawal_retires_only_target_bound(self):
        d = design()
        other = dict(obligation(key='other'), binding=dict(key='metric/y', subject='y', kind='metric', label='整件 Y 尺寸', unit='mm'))
        rules = dict(obligations=[obligation(), obligation('decision', 'confirmed'), other])
        commitments.extract(d, '旧X孔距80明确作废。其他要求不变。', rules, 'turn-2')
        self.assertEqual({r['id'] for r in rules['obligations']}, {'confirmed', 'other'})
        self.assertEqual(rules['retired_obligations'][0]['withdrawal']['turn'], 'turn-2')
        commitments.extract(d, obligation()['text'], rules, 'old-turn', prior=True)
        self.assertNotIn('old', {r['id'] for r in rules['obligations']})

    def test_questions_negation_and_conditional_do_not_withdraw(self):
        for request in ('是否撤销X孔距80？', '不要取消X孔距80', '如果旧X孔距80作废', '撤销X孔距80吗？', '不必取消X孔距80', '不需要取消X孔距80'):
            rules = dict(obligations=[obligation()])
            commitments.extract(design(), request, rules, 'test')
            self.assertEqual(rules['obligations'], [obligation()], request)
            self.assertNotIn('retired_obligations', rules)

    def test_numeric_replacement_keeps_previous_bound_in_history(self):
        rules = dict(obligations=[obligation()])
        commitments.extract(design(), 'X向孔距固定改为90mm', rules, 'new')
        self.assertEqual([r['value'] for r in rules['obligations']], [90])
        self.assertEqual(rules['retired_obligations'][0]['value'], 80)

    def test_withdrawal_does_not_guess_units_or_another_value(self):
        for request in ('旧X孔距80cm作废', '旧X孔距80度作废', '旧X孔距90mm作废'):
            rules = dict(obligations=[obligation()])
            commitments.extract(design(), request, rules, 'test')
            self.assertEqual(rules['obligations'], [obligation()], request)

    def test_conflicts_do_not_mix_units_or_different_quantities(self):
        a = obligation(value=80, op='ge')
        b = obligation(key='other', value=70, op='le')
        b['binding'] = dict(a['binding'], key='metric/x')
        self.assertEqual(commitments.conflicts(dict(obligations=[a, b])), [])
        b['binding'] = dict(a['binding'], unit='°')
        self.assertEqual(commitments.conflicts(dict(obligations=[a, b])), [])

    def test_conflict_stops_for_user_choice_without_mutating_authority(self):
        rules = dict(obligations=[obligation()])
        ctx = dict(context('X向孔距不得超过70mm', pending=design()), protections=rules)
        frozen = deepcopy(rules)
        gate = state.clarification(ctx)
        self.assertEqual(gate['clarifications'][0]['category'], 'scope')
        self.assertFalse(gate['features'])
        self.assertEqual(rules, frozen)


class IntegrationBoundaryTests(unittest.TestCase):
    @staticmethod
    def geometry_boundary():
        def demand(condition, message):
            if not condition:
                raise ValueError(message)
        return types.SimpleNamespace(demand=demand)

    def test_decoder_accepts_old_reply_but_rejects_forged_state(self):
        contract = isolated_module('m1_contract', 'model_contract.py', {'capabilities': types.SimpleNamespace()})
        schema = contract.BLUEPRINT
        obj = dict(title='板', summary='先做板', kind='single', requirements=[], assumptions=[], questions=[],
                   clarifications=[], parameters=[], limits=[], checks=[], reuse=[], groups=[])
        reply, normalized = proposal_io.decode(json.dumps(obj), schema)
        self.assertEqual(reply['function_notes'], [])
        self.assertIn('function_notes', normalized)
        obj['requirement_state'] = dict(verification='pass')
        with self.assertRaises(proposal_io.ResponseError):
            proposal_io.decode(json.dumps(obj), schema)

    def test_historical_full_reply_decodes_with_new_optional_notes(self):
        contract = isolated_module('m1_legacy_contract', 'model_contract.py', {'capabilities': types.SimpleNamespace()})
        historical = json.loads((ROOT / 'examples/打孔模板/固定回复.json').read_text())
        raw = historical[0]['replies'][-1]['response']
        reply, _ = proposal_io.decode(json.dumps(raw), contract.schema_for({'workspace': {'enabled': True}}))
        self.assertEqual(reply['function_notes'], [])
        self.assertEqual(reply['features'], raw['features'])
        patch = historical[1]['replies'][-1]['response']
        decoded, _ = proposal_io.decode(json.dumps(patch), contract.schema_for({'task': 'edit_features', 'workspace': {'enabled': True}}))
        self.assertEqual(decoded['function_notes'], [])
        self.assertEqual(decoded['function_updates'], [])

    def test_prepared_context_does_not_reuse_old_measurement_claims(self):
        pack = isolated_module('m1_context_pack', 'context_pack.py', {'assembly': types.SimpleNamespace()})
        d = design()
        d['function_notes'] = [note('保留四个孔')]
        state.sync(d, context('保留四个孔'))
        state.observe(d, dict(sha256='a', actual={'x': 80}, expected={'x': 80}), 'a', {'model.step': 'a'})
        d['parameters'][0]['value'] = 100
        ctx = context(pending=d, requirement_context={'functions': [{'verification': 'pass'}]})
        packet = pack.prepare(ctx)
        self.assertEqual(packet['requirement_context']['functions'][0]['verification']['state'], 'stale')
        self.assertEqual(packet['requirement_context']['functions'][0]['verification']['geometry_checks'], [])
        query = pack.repair({'design': deepcopy(d)}, d, context('继续修复'), [])
        self.assertEqual(query['requirement_context']['functions'][0]['text'], '保留四个孔')

    def test_decision_flow_cannot_build_over_explicit_missing_fact(self):
        flow = isolated_module('m1_decision_flow', 'decision_flow.py', {'geometry': self.geometry_boundary()})
        d = design()
        d.update(next_step='build')
        ctx = context('X向孔距尚未给出。请先问我。')
        ctx.update(decisions=[])
        turn = dict(id='t1', request=ctx['request'], delivery='build', goal='model')
        frame = flow.resolve(d, ctx, turn)
        self.assertEqual(frame['step'], 'ask')
        self.assertTrue(frame['continue_after_answer'])

    def test_agent_gate_runs_before_model_tools_or_part_trials(self):
        deps = {k: types.SimpleNamespace() for k in ('assembly', 'capabilities', 'context_pack', 'design_brief', 'execution')}
        deps['geometry'] = self.geometry_boundary()
        deps['milestones'] = types.SimpleNamespace(publish=Mock(), phrase=Mock())
        deps['decision_flow'] = types.SimpleNamespace()
        loop = isolated_module('m1_agent_loop', 'agent_loop.py', deps)
        invoke = Mock(side_effect=AssertionError('must not call model'))
        trace = {}
        proposal, meta = loop.generate(context('X向孔距尚未给出'), None, Mock(), invoke, trace, [], Mock())
        self.assertTrue(proposal['questions'])
        self.assertEqual(trace['requirement_gate']['state'], 'clarify')
        invoke.assert_not_called()


if __name__ == '__main__':
    unittest.main()
