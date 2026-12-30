"""Protocol/comparator tests only; synthetic observations never certify vision or CAD."""
from copy import deepcopy
import importlib.util
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('vision_protocol_verifier', ROOT/'verification.py')
v = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v)


class ProtocolTests(unittest.TestCase):
    def setUp(self):
        self.protocol = v.read(v.PROTOCOL)
        self.sha = v.digest(v.PROTOCOL)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.out = Path(self.tmp.name)/'run'

    def test_frozen_protocol_covers_nine_scenarios_and_eighteen_stages(self):
        v.validate(self.protocol)
        self.assertEqual(len(self.protocol['cases']), 9)
        self.assertEqual(sum(len(c['stages']) for c in self.protocol['cases']), 18)
        self.assertTrue(all(s['status'] == 'not_run' for c in self.protocol['cases'] for s in c['stages']))

    def test_ab_and_view_order_controls(self):
        for case_id in ('VIS-01','VIS-02','VIS-03'):
            case = next(c for c in self.protocol['cases'] if c['id']==case_id)
            a, b = case['stages']
            self.assertEqual(a['input']['text'], b['input']['text'])
            self.assertNotEqual(a['session'], b['session'])
        broken = deepcopy(self.protocol)
        broken['cases'][1]['stages'][1]['input']['text'] += '额外提示'
        with self.assertRaisesRegex(ValueError, '提示不相同'):
            v.validate(broken)
        broken = deepcopy(self.protocol)
        broken['cases'][1]['stages'][1]['session'] = 'fresh-a'
        with self.assertRaisesRegex(ValueError, '复用会话'):
            v.validate(broken)

    def test_unknown_profile_references_and_nonfinite_checks_are_rejected(self):
        for mutate in [lambda p:p['cases'][1]['stages'][0].update(geometry_profile='missing'),
                       lambda p:p['geometry_profiles']['plate_a'][2].update(expected=float('nan')),
                       lambda p:p['cases'][6]['stages'][1]['input'].update(replacement_source='OTHER/initial:plate_a')]:
            broken = deepcopy(self.protocol)
            mutate(broken)
            with self.assertRaises(ValueError):
                v.validate(broken)

    def test_bad_image_hash_and_traversal_are_rejected(self):
        broken = deepcopy(self.protocol)
        broken['images']['plate_a']['sha256'] = '0'*64
        with self.assertRaisesRegex(ValueError, '摘要'):
            v.validate(broken)
        broken['images']['plate_a']['path'] = '../outside.png'
        with self.assertRaisesRegex(ValueError, '相对路径'):
            v.validate(broken)

    def test_init_separates_inputs_from_oracle_and_does_not_overwrite(self):
        document = v.initialize(self.protocol, 'VIS-02', 'a', self.out, self.sha)
        self.assertEqual(v.digest(self.out/document['inputs'][0]['path']), self.protocol['images']['plate_a']['sha256'])
        self.assertEqual({p.name for p in (self.out/'input').iterdir()}, {'01-reference.png','prompt.txt','files.json'})
        manifest = v.read(self.out/'input/files.json')
        self.assertNotIn('expected', str(manifest))
        self.assertTrue(all(r['value'] is None for r in document['observations'].values()))
        with self.assertRaises(FileExistsError):
            v.initialize(self.protocol, 'VIS-02', 'a', self.out, self.sha)

    def test_invalid_file_vectors_are_provided_and_pinned(self):
        document = v.initialize(self.protocol, 'VIS-09', 'invalid', self.out, self.sha)
        self.assertEqual(document['inputs'], [])
        self.assertEqual(len(document['invalid_inputs']), 2)
        for row in document['invalid_inputs']:
            self.assertEqual(v.digest(self.out/row['path']), row['sha256'])
        self.assertTrue((self.out/'input/unsupported.gif').read_bytes().startswith(b'GIF89a'))
        self.assertFalse((self.out/'input/corrupt.png').read_bytes().startswith(b'\x89PNG'))

    def test_blank_measurements_do_not_pass(self):
        document = v.initialize(self.protocol, 'VIS-02', 'a', self.out, self.sha)
        result = v.evaluate(self.protocol, document, self.out, self.sha)
        self.assertFalse(result['comparison_passed'])
        self.assertTrue(all(c['status'] == 'pending' for c in result['checks']))
        self.assertTrue(result['problems'])

    def synthetic_document(self, case='VIS-02', stage='a'):
        """Fabricated comparator input in a temp dir. NOT a test execution receipt."""
        document = v.initialize(self.protocol, case, stage, self.out, self.sha)
        document['provenance'] = {k:'synthetic comparator unit test' for k in document['provenance']}
        document['configuration'].update(application_commit='synthetic', platform='unit-test', provider='none',
                                         requested_model='not-called', protocol='none', sdk_version='not-installed')
        document.update(session_id='synthetic', output_build='synthetic-not-a-real-build')
        suffixes = {'step':'.step', 'source':'.py'}
        for kind in document['artifacts']:
            path = self.out/'evidence'/(kind+suffixes.get(kind,'.txt'))
            path.write_text('Synthetic comparison fixture only; no image recognition or CAD measurement.\n')
            document['artifacts'][kind] = dict(path=path.relative_to(self.out).as_posix(), sha256=v.digest(path))
        raw = self.out/'evidence/synthetic-observations.txt'
        raw.write_text('Synthetic comparison fixture, not real observations.\n')
        _, selected = v.find(self.protocol, case, stage)
        for check in v.checks(self.protocol, selected):
            document['observations'][check['id']] = dict(value=check['expected'], evidence=['evidence/synthetic-observations.txt'], note='comparator only')
        return document

    def test_complete_synthetic_table_only_proves_comparator_behavior(self):
        document = self.synthetic_document()
        result = v.evaluate(self.protocol, document, self.out, self.sha)
        self.assertTrue(result['comparison_passed'])
        self.assertIn('不自动识图', result['scope'])
        self.assertIn('裁定分数', result['scope'])

    def test_wrong_hole_count_and_outside_tolerance_fail(self):
        document = self.synthetic_document()
        document['observations']['holes.count']['value'] = 6
        document['observations']['pocket.depth']['value'] = 5.2
        result = v.evaluate(self.protocol, document, self.out, self.sha)
        failed = {r['id'] for r in result['checks'] if r['status']=='fail'}
        self.assertEqual(failed, {'holes.count','pocket.depth'})
        self.assertFalse(result['comparison_passed'])

    def test_no_implicit_numeric_or_boolean_conversion(self):
        document = self.synthetic_document()
        document['observations']['holes.count']['value'] = '4'
        document['observations']['solid.valid']['value'] = 1
        self.assertFalse(v.evaluate(self.protocol, document, self.out, self.sha)['comparison_passed'])

    def test_stale_protocol_and_step_hash_fail(self):
        document = self.synthetic_document()
        document['protocol_sha256'] = '0'*64
        (self.out/document['artifacts']['step']['path']).write_text('changed')
        result = v.evaluate(self.protocol, document, self.out, self.sha)
        self.assertFalse(result['comparison_passed'])
        self.assertGreaterEqual(len(result['problems']), 2)

    def test_input_mutation_or_role_swap_fail(self):
        document = self.synthetic_document('VIS-03', 'top_first')
        document['inputs'][0]['role'] = 'section'
        result = v.evaluate(self.protocol, document, self.out, self.sha)
        self.assertFalse(result['comparison_passed'])
        self.assertTrue(any('slot或角色' in p for p in result['problems']))

    def test_template_source_or_step_cannot_substitute_observation(self):
        document = self.synthetic_document()
        for key in ['review/measurements.json', document['artifacts']['source']['path'], document['artifacts']['step']['path']]:
            document['observations']['holes.count']['evidence'] = [key]
            self.assertFalse(v.evaluate(self.protocol, document, self.out, self.sha)['comparison_passed'])

    def test_missing_observation_and_unknown_id_cannot_pass(self):
        document = self.synthetic_document()
        del document['observations']['holes.count']
        document['observations']['unregistered'] = dict(value=True, evidence=[])
        result = v.evaluate(self.protocol, document, self.out, self.sha)
        self.assertFalse(result['comparison_passed'])
        self.assertTrue(any('未知检查' in p for p in result['problems']))

    def test_non_geometry_negative_case_needs_no_fake_step(self):
        document = self.synthetic_document('VIS-09','blocked')
        self.assertNotIn('step', document['artifacts'])
        self.assertTrue(v.evaluate(self.protocol, document, self.out, self.sha)['comparison_passed'])


if __name__ == '__main__':
    unittest.main()
