"""CAD-backed T3 gauge regression. Synthetic geometry is not a real model result."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'prod_verification'))
import measure_t3 as gauge
import verification


class T3Measurements(unittest.TestCase):
    def test_all_three_stages(self):
        protocol = verification.read(verification.PROTOCOL)
        for stage, width, grip in [('baseline',100,False),('width_change',110,False),('grip_opening',110,True)]:
            with self.subTest(stage=stage):
                bodies = gauge.reference(width, grip)
                values, _ = gauge.analyze(bodies, {key:{'occurrence':key} for key in bodies}, width, grip)
                _, spec = verification.find(protocol, 'T3', stage)
                for check in spec['checks']:
                    self.assertTrue(verification.compare(check, values[check['id']]), (check['id'], values[check['id']]))

    def test_old_tray_width_after_shell_change_fails(self):
        bodies = gauge.reference(110, False)
        bodies['tray'] = gauge.reference(100, False)['tray']
        values, _ = gauge.analyze(bodies, {key:{} for key in bodies},110,False)
        self.assertFalse(values['no_extra'])
        self.assertAlmostEqual(values['right_gap'],10.5)

    def test_missing_grip_is_not_passed(self):
        bodies = gauge.reference(110, False)
        values, _ = gauge.analyze(bodies, {key:{} for key in bodies},110,True)
        self.assertEqual(values['grip_count'],0)
        self.assertIsNone(values['grip_width'])
        self.assertFalse(values['grip_through'])

    def test_direct_width_change_preserves_explicit_grip_coordinates(self):
        bodies=gauge.reference(120,True,grip_x=45)
        values,raw=gauge.analyze(bodies,{key:{} for key in bodies},120,True,grip_x=45)
        self.assertTrue(raw['reference_equivalent'])
        self.assertEqual(values['shell_width'],120)
        self.assertEqual(values['tray_width'],113)
        self.assertEqual(values['grip_xmin'],45)
        _,wrong=gauge.analyze(bodies,{key:{} for key in bodies},120,True)
        self.assertFalse(wrong['reference_equivalent'])


if __name__ == '__main__':
    unittest.main()
