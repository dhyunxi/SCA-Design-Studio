"""Frozen input and reviewer separation for the one-image V2 experiment."""
import hashlib,json
from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parent


class DrawingCaseTests(unittest.TestCase):
    def setUp(self):self.case=json.loads((ROOT/'v2_drawing_case.json').read_text(encoding='utf-8'))

    def test_one_image_is_exactly_the_frozen_drawing(self):
        self.assertEqual(len(self.case['input']['images']),1)
        image=self.case['input']['images'][0]
        self.assertEqual(hashlib.sha256((ROOT/image['path']).read_bytes()).hexdigest(),image['sha256'])
        self.assertEqual(image['role'],'drawing')

    def test_reviewer_answers_not_in_visible_text(self):
        self.assertNotIn('review_only',self.case['input'])
        for answer in ['120','80','D6','50','60','40']:
            self.assertNotIn(answer,self.case['input']['text'])
        self.assertIn('不要建模',self.case['input']['text'])

    def test_reviewer_geometry_and_checks_are_consistent(self):
        facts=self.case['review_only']
        self.assertEqual(facts['pocket']['depth']+facts['pocket']['floor'],facts['plate_size'][2])
        self.assertEqual(len(facts['hole_centers']['x'])*len(facts['hole_centers']['y']),facts['holes']['count'])
        self.assertEqual(len(self.case['checks']),len(set(self.case['checks'])))


if __name__=='__main__':unittest.main()
