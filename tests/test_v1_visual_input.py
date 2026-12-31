"""Offline V1 evidence: real serialization/storage with isolated SDK, HTTP and credentials.

No test sends requests or asserts that a provider recognizes an image.
"""
import base64
from copy import deepcopy
from dataclasses import replace
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / '需求工作台'
sys.path.insert(0, str(APP))
import visual_input as visual
import provider_settings as providers

A = (ROOT / 'tests/vision_verification/input-a.png').read_bytes()
B = (ROOT / 'tests/vision_verification/input-b.png').read_bytes()


def demand(ok, message):
    if not ok:
        raise ValueError(message)


def load(name, file, dependencies):
    spec = importlib.util.spec_from_file_location(name, APP / file)
    result = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, dependencies):
        spec.loader.exec_module(result)
    return result


def profile(fmt='chat'):
    return providers.Profile(id='1' * 32, base='https://example.test', path='/api', model='test-vision',
                             format=fmt, key='fake-secret-never-write', stream=False)


def upload(raw=A, name='drawing.png', **extra):
    return dict(filename=name, image='data:image/png;base64,' + base64.b64encode(raw).decode(), **extra)


class SourceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        geo = types.SimpleNamespace(demand=demand)
        self.memory = load('v1_memory', 'memory.py', {'geometry': geo})
        self.assets = load('v1_assets', 'assets.py', {'geometry': geo, 'memory': self.memory,
                                                 'execution': types.SimpleNamespace()})
        self.state = dict(id='project-test', revision=7, history=[], turns=[], attachments=[])

    def gather(self, *files):
        refs, docs, text, images = self.assets.gather(self.folder, self.state, {'files': list(files)})
        self.state['turns'].append(dict(files=refs))
        return refs, images

    def test_exact_originals_and_roles_are_saved(self):
        refs, images = self.gather(upload(role='front'))
        ticket = refs[0]
        self.assertEqual((self.folder / 'sources' / ticket['sha']).read_bytes(), A)
        self.assertEqual(ticket['source_revision'], 1)
        manifest = visual.manifest(self.state, refs, images)
        self.assertEqual(manifest['images'][0]['role'], 'front')
        self.assertEqual(manifest['images'][0]['sha256'], visual.sha(A))
        self.assertEqual(manifest['model_id'], 'project-test')
        self.assertEqual(manifest['project_revision'], 7)
        self.assertEqual(manifest['revision_kind'], 'empty')

    def test_changed_same_name_is_new_version_and_old_is_retrievable(self):
        old, _ = self.gather(upload())
        new, _ = self.gather(upload(B))
        self.assertEqual(new[0]['source_id'], old[0]['source_id'])
        self.assertEqual(new[0]['source_revision'], 2)
        self.assertEqual(new[0]['supersedes'], old[0]['id'])
        fetched = self.memory.fetch(self.folder, self.state, old[0]['id'])
        self.assertEqual(base64.b64decode(fetched['original']), A)
        self.assertEqual(fetched['source_revision'], 1)

    def test_reusing_old_version_does_not_allocate_new_revision(self):
        old, _ = self.gather(upload())
        self.gather(upload(B))
        reused, images = self.gather({'source': old[0]['id']})
        self.assertEqual(reused[0]['source_revision'], 1)
        self.assertEqual(reused[0]['source_id'], old[0]['source_id'])
        self.assertEqual(images[1], A)
        newest, _ = self.gather(upload(B, replaces=old[0]['id']))
        self.assertEqual(newest[0]['source_revision'], 3)

    def test_explicit_replacement_across_names(self):
        old, _ = self.gather(upload())
        new, _ = self.gather(upload(B, 'new-name.png', replaces=old[0]['id']))
        self.assertEqual(new[0]['source_revision'], 2)
        self.assertEqual(new[0]['replacement_of'], old[0]['id'])
        with self.assertRaisesRegex(ValueError, '未找到本项目'):
            self.gather(upload(B, replaces='other-project'))

    def test_duplicate_or_invalid_image_leaves_no_sources(self):
        for files in [(upload(), upload()), (upload(), upload(b'not a PNG')),
                      (upload(role='unknown'),), (dict(filename='x.gif', image='data:image/gif;base64,R0lG'),)]:
            with self.subTest(files=len(files)), self.assertRaises(ValueError):
                self.assets.gather(self.folder, self.state, {'files': list(files)})
            self.assertFalse((self.folder / 'sources').exists())

    def test_multi_image_order_and_roles_survive_reuse(self):
        refs, images = self.gather(upload(role='front'), upload(B, 'side.png', role='side'))
        manifest = visual.manifest(self.state, refs, images)
        self.assertEqual([r['slot'] for r in manifest['images']], [1, 2])
        self.assertEqual([r['role'] for r in manifest['images']], ['front', 'side'])
        reused, images = self.gather({'source': refs[1]['id']})
        self.assertEqual(reused[0]['role'], 'side')
        self.assertEqual(images[1], B)

    def test_original_corruption_is_not_reused(self):
        refs, _ = self.gather(upload())
        (self.folder / 'sources' / refs[0]['sha']).write_bytes(B)
        with self.assertRaisesRegex(ValueError, '版本不符'):
            self.gather({'source': refs[0]['id']})

    def test_model_binding_uses_existing_build_or_proposal(self):
        self.state['draft'] = {'build': 'actual-build', 'design': {'features': []}}
        self.assertEqual(visual.binding(self.state)['model_revision'], 'actual-build')
        del self.state['draft']['build']
        self.assertEqual(visual.binding(self.state)['revision_kind'], 'proposal')
        self.assertEqual(visual.binding(self.state)['model_revision'], visual.identity({'features': []}))

    def test_manifest_rejects_wrong_order_and_count(self):
        refs, images = self.gather(upload(), upload(B, 'b.png'))
        with self.assertRaisesRegex(ValueError, '摘要'):
            visual.manifest(self.state, refs, list(reversed(images)))
        with self.assertRaisesRegex(ValueError, '数量'):
            visual.manifest(self.state, refs, None)


class TransportTests(unittest.TestCase):
    def setUp(self):
        self.schema = dict(type='object', properties={}, required=[], additionalProperties=False)
        contract = types.SimpleNamespace(prompt=lambda d: json.dumps(d), SCHEMA=self.schema, REPAIR_SCHEMA=self.schema,
                                         PLAN_SCHEMA=self.schema, IDEA_SCHEMA=self.schema, TASK_SCHEMAS={},
                                         schema_for=lambda d:self.schema)
        self.deps = patch.dict(sys.modules, {'model_contract': contract})
        self.deps.start()
        self.addCleanup(self.deps.stop)
        self.api = load('v1_model_api', 'model_api.py', {'model_contract': contract})
        self.records = []
        self.watch = Mock(provider=profile())
        self.watch.desk.select_skills = Mock()
        self.watch.desk.record_visual.side_effect = lambda r:self.records.append(deepcopy(r))
        self.record = patch.object(providers, 'record', return_value={})
        self.record.start()
        self.addCleanup(self.record.stop)
        self.con = Mock()
        self.con.sock = None
        self.http = patch.object(self.api.http.client, 'HTTPSConnection', return_value=self.con)
        self.http.start()
        self.addCleanup(self.http.stop)
        self.timer = patch.object(self.api.threading, 'Timer')
        self.timer.start()
        self.addCleanup(self.timer.stop)
        self.response(200)

    def response(self, status, fmt='chat', text='{}'):
        obj = {'model':'test-reported', 'choices':[{'finish_reason':'stop', 'message':{'content':text}}]}
        if fmt == 'responses':
            obj = dict(model='test-reported', status='completed', output_text=text)
        elif fmt == 'messages':
            obj = dict(model='test-reported', stop_reason='end_turn', content=[dict(type='text', text=text)])
        res = io.BytesIO(json.dumps(obj).encode())
        res.status = status
        res.getheader = lambda key, default='': 'application/json'
        self.con.getresponse.return_value = res

    def test_three_formats_preserve_image_bytes_in_actual_http_body(self):
        for fmt in providers.FORMATS:
            with self.subTest(fmt=fmt):
                self.watch.provider = profile(fmt)
                self.response(200, fmt)
                _, metrics = self.api.infer({}, [('png', A), ('png', B)], self.watch)
                wire = self.con.request.call_args.kwargs['body']
                receipt = metrics['visual_input']
                self.assertEqual(receipt['status'], 'response_received')
                self.assertEqual(receipt['interpretation'], 'unverified')
                self.assertEqual(receipt['attempts'][0]['payload_sha256'], visual.sha(wire))
                self.assertTrue(receipt['attempts'][0]['submitted'])
                self.assertEqual(receipt['attempts'][0]['http'], 200)
                self.assertEqual(receipt['image_count'], 2)
                self.assertEqual([i['sha256'] for i in receipt['images']], [visual.sha(A), visual.sha(B)])
                audit = json.dumps(self.records[-1])
                self.assertNotIn('fake-secret', audit)
                self.assertNotIn(base64.b64encode(A).decode(), audit)

    def test_http_rejection_keeps_unverified_evidence(self):
        self.response(400)
        with self.assertRaisesRegex(RuntimeError, 'HTTP 400'):
            self.api.infer({}, ('png', A), self.watch)
        self.assertEqual(len(self.records), 1)
        fact = self.records[0]
        self.assertEqual(fact['status'], 'failed')
        self.assertEqual(fact['attempts'][0]['status'], 'http_rejected')
        self.assertEqual(fact['interpretation'], 'unverified')
        self.assertEqual(self.con.request.call_count, 1)

    def test_network_failure_never_claims_submission_or_retries(self):
        self.con.connect.side_effect = OSError('offline')
        with self.assertRaises(RuntimeError):
            self.api.infer({}, ('png', A), self.watch)
        fact = self.records[0]['attempts'][0]
        self.assertFalse(fact['submitted'])
        self.assertEqual(fact['status'], 'not_submitted')
        self.con.request.assert_not_called()

    def test_partial_send_is_unconfirmed_and_never_retried(self):
        self.con.request.side_effect = OSError('partial write')
        with self.assertRaises(RuntimeError):
            self.api.infer({}, ('png', A), self.watch)
        fact = self.records[0]['attempts'][0]
        self.assertTrue(fact['submission_started'])
        self.assertFalse(fact['submitted'])
        self.assertEqual(fact['status'], 'transport_unconfirmed')
        self.assertEqual(self.con.request.call_count, 1)

    def test_pro_policy_blocks_before_http(self):
        self.watch.provider = providers.Profile(model='deepseek-v4-pro')
        with self.assertRaisesRegex(ValueError, '不允许'):
            self.api.infer({}, ('png', A), self.watch)
        self.con.request.assert_not_called()
        self.assertEqual(self.records[0]['capability']['policy'], 'blocked')
        self.assertEqual(self.records[0]['attempts'], [])

    def test_bad_container_fails_before_http(self):
        with self.assertRaises(ValueError):
            self.api.infer({}, ('png', b'fake'), self.watch)
        self.con.request.assert_not_called()

    def test_capability_is_not_inferred_from_name_or_connection(self):
        self.assertEqual(profile().media_capability()['policy'], 'allowed_unverified')
        self.assertEqual(providers.Profile().media_capability()['recognition'], 'unverified')
        self.response(200, text='{"ok":true}')
        with patch.object(providers, 'record', return_value={}):
            result = self.api.probe(profile())
        self.assertEqual(result['scope'], 'text_connection_only')
        self.assertEqual(result['vision'], 'unverified')

    def test_audit_failure_does_not_repeat_or_discard_response(self):
        self.watch.desk.record_visual.side_effect = OSError('cannot write')
        _, metrics = self.api.infer({}, ('png', A), self.watch)
        self.assertEqual(metrics['visual_input']['status'], 'response_received')
        self.assertEqual(self.con.request.call_count, 1)

    def test_historical_image_metadata_is_explicitly_not_resent(self):
        data = {'visual_input': {'images':[{'sha256':visual.sha(A)}], 'model_id':'p'}}
        _, metrics = self.api.infer(data, None, self.watch)
        receipt = metrics['visual_input']
        self.assertTrue(receipt['prior_images_not_resent'])
        self.assertEqual(receipt['image_count'], 0)
        wire = json.loads(self.con.request.call_args.kwargs['body'])
        prompt = json.loads(wire['messages'][1]['content'])
        self.assertEqual(prompt['visual_input']['images'], [])
        self.assertIn('没有附图', prompt['visual_input']['policy'])
        self.assertEqual(data['visual_input']['images'][0]['sha256'], visual.sha(A))

    def test_envelope_missing_reordered_and_altered_images_fail(self):
        payload = self.api.body(profile(), 'guide', 'question', [('png', A), ('png', B)])
        expected = [visual.image_info('png', A), visual.image_info('png', B)]
        content = payload['messages'][1]['content']
        content[1], content[2] = content[2], content[1]
        with self.assertRaisesRegex(ValueError, '顺序'):
            visual.inspect_payload(profile(), payload, expected)
        content.pop()
        with self.assertRaisesRegex(ValueError, '缺失'):
            visual.inspect_payload(profile(), payload, expected)

    def test_mismatched_source_manifest_fails_before_http(self):
        data = {'visual_input': {'images':[{'sha256':visual.sha(B)}]}}
        with self.assertRaisesRegex(ValueError, '所选来源不一致'):
            self.api.infer(data, ('png', A), self.watch)
        self.con.request.assert_not_called()

    def test_v2_observations_bind_actual_receipt_and_leave_design_fields(self):
        claim=dict(id='shape',slot=1,kind='visible_shape',text='可见轮廓',quote='',region=[0,0,1,1],
                   parameters=[],features=[],components=[])
        response=dict(title='测试',visual_evidence=[claim])
        with patch.object(self.api,'_infer',return_value=(response,{'model':'offline-stub'})):
            answer,metrics=self.api.infer({},('png',A),self.watch)
        self.assertNotIn('visual_evidence',answer)
        observation=metrics['visual_evidence']['rows'][0]
        self.assertEqual(observation['source']['sha256'],visual.sha(A))
        self.assertEqual(observation['request_id'],metrics['visual_input']['id'])
        self.assertEqual(observation['interpretation'],'unverified')

    def test_saved_source_flows_to_actual_request_receipt(self):
        geometry = types.SimpleNamespace(demand=demand)
        memory = load('v1_flow_memory', 'memory.py', {'geometry':geometry})
        assets = load('v1_flow_assets', 'assets.py', {'geometry':geometry, 'memory':memory,
                                                   'execution':types.SimpleNamespace()})
        with tempfile.TemporaryDirectory() as directory:
            state = dict(id='flow-project', revision=11, history=[], turns=[])
            refs, _, _, packed = assets.gather(Path(directory), state,
                                              {'files':[upload(role='front'), upload(B, 'side.png', role='side')]})
            data = {'visual_input':visual.manifest(state, refs, packed)}
            _, metrics = self.api.infer(data, packed, self.watch)
            receipt = metrics['visual_input']
            self.assertEqual(receipt['model_binding']['model_id'], 'flow-project')
            self.assertEqual(receipt['model_binding']['project_revision'], 11)
            self.assertEqual([r['attachment_id'] for r in receipt['images']], [r['id'] for r in refs])
            self.assertEqual([r['role'] for r in receipt['images']], ['front', 'side'])
            for row in receipt['images']:
                self.assertEqual((Path(directory) / 'sources' / row['sha256']).read_bytes(),
                                 A if row['slot'] == 1 else B)

    def test_workspace_keeps_receipts_without_image_bytes(self):
        geo = types.SimpleNamespace(demand=demand, FUN={}, MATH=set(), QL={})
        with tempfile.TemporaryDirectory() as directory, patch.dict(sys.modules, {'geometry':geo}):
            root = Path(directory).resolve()
            work = load('v1_receipt_workspace', 'design_kit/local_work.py', {'geometry':geo})

            def temporary_safe(base, key, **kwargs):
                base = Path(base).resolve()
                result = base / key
                demand(base.is_relative_to(root) and not Path(key).is_absolute() and
                       result.resolve().is_relative_to(base) and '..' not in Path(key).parts, 'temporary boundary')
                return result

            with patch.object(work, 'safe', temporary_safe):
                desk = work.Desk(root, root / 'project', 'b' * 32)
                self.watch.desk = desk
                self.api.infer({}, ('png', A), self.watch)
                recorded = json.loads((desk.directory / 'run/visual_requests.json').read_text())
                self.assertEqual(recorded[0]['attempts'][0]['http'], 200)
                self.assertNotIn(base64.b64encode(A).decode(), json.dumps(recorded))

    def test_wrong_mime_and_excessive_input_are_rejected(self):
        with self.assertRaises(ValueError):
            visual.image_info('jpeg', A)
        with self.assertRaises(ValueError):
            visual.images([('png', A)] * 7)

    def test_unsupported_protocol_fails_instead_of_using_messages(self):
        with self.assertRaisesRegex(ValueError, '协议无效'):
            self.api.body(replace(profile(), format='unknown'), '', '', [('png', A)])


if __name__ == '__main__':
    unittest.main()
