"""CAD-backed checks for the independent T2 gauge; requires the Windows SCA runtime."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'prod_verification'))
import measure_t2 as gauge
import verification


class T2Measurements(unittest.TestCase):
    def test_three_stages_meet_frozen_protocol(self):
        protocol = verification.read(verification.PROTOCOL)
        for stage, d, w in [('baseline', 10, 20), ('diameter_change', 12, 20), ('wheel_width_change', 12, 24)]:
            with self.subTest(stage=stage):
                values, raw = gauge.analyze(gauge.reference(d, w), {r: {'occurrence': r} for r in gauge.ROLES}, d, w)
                _, spec = verification.find(protocol, 'T2', stage)
                for check in spec['checks']:
                    self.assertTrue(verification.compare(check, values[check['id']]), check['id'])

    def test_old_wheel_hole_after_shaft_change_is_rejected(self):
        bodies = gauge.reference(12, 20)
        bodies['wheel'] = gauge.reference(10, 20)['wheel']
        values, raw = gauge.analyze(bodies, {r: {'occurrence': r} for r in gauge.ROLES}, 12, 20)
        self.assertFalse(values['no_extra'])
        self.assertGreater(values['intersection_volume'], .001)
        self.assertLess(values['radial_gap'], 0)

    def test_shifted_cap_breaks_clearance_and_position(self):
        from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
        from OCP.gp import gp_Trsf, gp_Vec
        bodies = gauge.reference(12, 24)
        move = gp_Trsf()
        move.SetTranslation(gp_Vec(0, 0, -1))
        bodies['cap'] = BRepBuilderAPI_Transform(bodies['cap'], move, True).Shape()
        values, _ = gauge.analyze(bodies, {r: {'occurrence': r} for r in gauge.ROLES}, 12, 24)
        self.assertFalse(values['four_roles'])
        self.assertAlmostEqual(values['upper_axial_gap'], -.5)

    def test_unknown_identity_requires_explicit_mapping(self):
        bodies = gauge.reference(10, 20)
        bodies['unknown'] = bodies.pop('shaft')
        with self.assertRaises(ValueError):
            gauge.analyze(bodies, {}, 10, 20)


if __name__ == '__main__':
    unittest.main()
