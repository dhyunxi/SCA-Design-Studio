"""Real OCP regressions for enclosed sliding fits and detached-part rejection."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'prod_verification'))
import measure_t3 as gauge
from measure_t2 import assembly_check as ac
from OCP.BRepAlgoAPI import BRepAlgoAPI_Fuse


def parts(axis='-Y', travel=40, rotation='none'):
    return [dict(id='shell',label='外壳',body='shell',definition='unit0',parent='',
                 axis='fixed',travel=0,rotation_axis='none',meaning='',interface=[0,0,0]),
            dict(id='tray',label='托盒',body='tray',definition='unit1',parent='shell',
                 axis=axis,travel=travel,rotation_axis=rotation,meaning='滑动配合',interface=[50,0,0])]


class SlidingGuideTests(unittest.TestCase):
    def fit(self,bodies,**kwargs):
        return ac.fit(parts(**kwargs),bodies,design={'interface_policy':{'auto':False}})

    def assert_detached(self,bodies,**kwargs):
        with self.assertRaises(ac.Clash) as error:
            self.fit(bodies,**kwargs)
        self.assertEqual(error.exception.meta['code'],'detached')

    def test_t3_all_stages_with_clearance_pass(self):
        for width,grip in [(100,False),(110,False),(110,True)]:
            with self.subTest(width=width,grip=grip):
                result=self.fit(gauge.reference(width,grip))
                link=result['connections'][0]
                self.assertFalse(link['touching'])
                self.assertAlmostEqual(link['distance_mm'],.5)
                self.assertEqual([r['axis'] for r in link['sliding_guide']['transverse']],['X','Z'])
                self.assertEqual(result['motions'][0]['vector'],[0,-40,0])

    def test_fixed_part_still_requires_attachment(self):
        self.assert_detached(gauge.reference(100,False),axis='fixed',travel=0)

    def test_declared_slide_without_real_guidance_fails(self):
        bodies=gauge.reference(100,False)
        bodies['tray']=gauge.box(40,20,15,20,20,10)
        self.assert_detached(bodies)

    def test_only_one_transverse_axis_constrained_fails(self):
        bodies=gauge.reference(100,False)
        bodies['tray']=gauge.box(3.5,10,15,93,50,10)
        self.assert_detached(bodies)

    def test_excessive_transverse_clearance_fails(self):
        bodies=gauge.reference(100,False)
        bodies['tray']=gauge.box(10,5,10,80,65,20)
        self.assert_detached(bodies)

    def test_outside_parent_and_zero_travel_fail(self):
        bodies=gauge.reference(100,False)
        bodies['tray']=ac.move(bodies['tray'],[150,0,0])
        self.assert_detached(bodies)
        self.assert_detached(gauge.reference(100,False),travel=0)

    def test_rotation_cannot_use_sliding_exception(self):
        self.assert_detached(gauge.reference(100,False),rotation='Z')

    def test_initial_collision_still_fails(self):
        bodies=gauge.reference(100,False)
        bodies['tray']=ac.move(bodies['tray'],[-1,0,0])
        with self.assertRaises(ac.Clash) as error:self.fit(bodies)
        self.assertEqual(error.exception.meta['code'],'collision')

    def test_wrong_motion_axis_still_hits_wall(self):
        with self.assertRaises(ac.Clash) as error:
            self.fit(gauge.reference(100,False),axis='Y')
        self.assertEqual(error.exception.meta['code'],'blocked')

    def test_obstacle_in_travel_is_not_waived(self):
        bodies=gauge.reference(100,False)
        # Extend the left wall to connect the front stop to the shell. The
        # extension stays outside the tray, leaving its initial pose clear.
        extended=gauge.boolean(BRepAlgoAPI_Fuse,bodies['shell'],gauge.box(0,-10,0,3,11,40))
        bodies['shell']=gauge.boolean(BRepAlgoAPI_Fuse,extended,gauge.box(0,-10,0,100,2,40))
        ac.sp.check_body(bodies['shell'])
        self.assertLessEqual(ac.common(bodies['shell'],bodies['tray']),ac.EPS)
        with self.assertRaises(ac.Clash) as error:self.fit(bodies)
        self.assertEqual(error.exception.meta['code'],'blocked')


if __name__=='__main__':unittest.main()
