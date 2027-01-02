"""Synthetic comparator checks, never evidence that a CAD task passed."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest

import verification as v


class ComparisonTests(unittest.TestCase):
    def setUp(self):
        self.protocol = v.validate(v.read(v.PROTOCOL))
        self.sha = v.digest(v.PROTOCOL)

    def test_protocol_stages_and_fixed_relations(self):
        for case in self.protocol['cases']:
            self.assertEqual(len(case['stages']), 3)
        _, stage = v.find(self.protocol, 'T2', 'wheel_width_change')
        values = {c['id']: c['expected'] for c in stage['checks']}
        self.assertAlmostEqual((values['wheel_bore'] - values['shaft_d']) / 2, values['radial_gap'])
        self.assertAlmostEqual(values['cap_zmin'] - values['wheel_zmin'] - values['wheel_width'], .5)
        self.assertAlmostEqual(values['shaft_zmax'] - values['cap_zmin'], 3)

    def test_missing_observations_never_pass(self):
        d = v.template(self.protocol, 'T1', 'baseline', self.sha)
        with tempfile.TemporaryDirectory() as tmp:
            r = v.evaluate(d, Path(tmp), self.protocol, self.sha)
        self.assertFalse(r['comparison_passed'])
        self.assertTrue(all(c['status'] == 'pending' for c in r['checks']))

    def test_types_nonfinite_and_tolerances(self):
        n = dict(operator='near', expected=.2, tolerance=.02)
        for bad in (None, True, '.2', float('nan'), float('inf'), .25):
            self.assertFalse(v.compare(n, bad))
        self.assertTrue(v.compare(n, .22))
        self.assertFalse(v.compare(dict(operator='eq', expected=True), 1))
        self.assertFalse(v.compare(dict(operator='eq', expected=4), True))
        self.assertFalse(v.compare(dict(operator='eq', expected=4), 4.0))

    def test_evidence_hash_and_protocol_are_required(self):
        d = v.template(self.protocol, 'T2', 'baseline', self.sha)
        _, stage = v.find(self.protocol, 'T2', 'baseline')
        d['provenance'] = dict(operator='synthetic-test', tool_version='test', observed_at='test', method='synthetic; not CAD')
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'model.step').write_text('synthetic bytes, not real STEP')
            (root / 'observations.txt').write_text('Synthetic comparator test, not real measurement')
            d['artifact']['sha256'] = v.digest(root / 'model.step')
            for c in stage['checks']:
                d['observations'][c['id']] = dict(value=c['expected'], evidence=['observations.txt'])
            self.assertTrue(v.evaluate(d, root, self.protocol, self.sha)['comparison_passed'])
            for key in ('protocol', 'artifact', 'evidence', 'missing', 'extra'):
                changed = deepcopy(d)
                if key == 'protocol':
                    changed['protocol_sha256'] = 'old'
                elif key == 'artifact':
                    changed['artifact']['sha256'] = 'wrong'
                elif key == 'evidence':
                    changed['observations']['valid']['evidence'] = []
                elif key == 'missing':
                    del changed['observations']['valid']
                else:
                    changed['observations']['invented'] = dict(value=True)
                self.assertFalse(v.evaluate(changed, root, self.protocol, self.sha)['comparison_passed'], key)

    def test_reject_evidence_outside_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            for bad in ('../other', '/tmp/other', 'C:/other', 'a\\b'):
                with self.assertRaises(ValueError):
                    v.relative_file(Path(tmp), bad)


if __name__ == '__main__':
    unittest.main()
