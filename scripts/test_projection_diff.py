"""Synthetic image-pair checks, no uploaded content or saved slide pixels."""
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from projection_diff import compare, compare_project, normalized_box, page_map


class ProjectionDiff(unittest.TestCase):
    def setUp(self):
        self.page=Image.new('RGB',(960,540),'#EEE7CF')
        self.page.paste('#344D35',(90,48,670,163))
        self.page.paste('#A63825',(730,43,880,168))

    def test_identical_is_never_automatic_visual_approval(self):
        same=compare(self.page,self.page)
        self.assertFalse(same['inspect'])
        self.assertEqual(same['changed_fraction'],0)
        self.assertNotIn('status',same)

    def test_different_output_sizes_and_tiny_subpixel_shifts(self):
        other=self.page.resize((1920,1080))
        self.assertFalse(compare(self.page,other)['inspect'])
        near=self.page.copy()
        near.paste(self.page,(1,1))
        self.assertFalse(compare(self.page,near)['inspect'])

    def test_missing_layer_and_region_both_directions(self):
        other=self.page.copy()
        other.paste('#EEE7CF',(90,48,670,163))
        for left,right in ((self.page,other),(other,self.page)):
            result=compare(left,right,bounds={'display':dict(x=150,y=80,w=966,h=192)},canvas=(1600,900))
            self.assertTrue(result['inspect'])
            self.assertEqual(result['hotspots'][0]['id'],'display')
            self.assertIsNotNone(result['peak_region'])

    def test_evidence_lost_in_small_label(self):
        other=self.page.copy()
        other.paste('#112233',(184,321,236,341))
        result=compare(other,self.page,bounds={'mark':dict(x=180,y=320,w=60,h=24)})
        self.assertLess(result['changed_fraction'],.01)
        self.assertTrue(result['inspect'])
        self.assertEqual(result['hotspots'][0]['id'],'mark')

    def test_cropped_page_is_not_a_valid_scale_match(self):
        with self.assertRaisesRegex(ValueError,'aspect'):
            compare(self.page,self.page.crop((0,0,660,540)))

    def test_invalid_boxes_are_not_compared(self):
        for r in (None,{},dict(x=10,y=50,w=0,h=3),dict(x=0,y=5,w=float('nan'),h=2)):
            self.assertIsNone(normalized_box(r,(960,540)))

    def test_incomplete_or_failed_reports_rejected(self):
        for info in ({'status':'failed','pages':[{'page':1}]},{'status':'passed','pages':[{'page':2}]}):
            with self.assertRaises(ValueError):page_map(info)
        with patch('project_state.read',return_value={'pages':[{'page':1}]}), \
             patch('review_evidence.page_evidence',side_effect=ValueError('stale presentation')):
            with self.assertRaisesRegex(ValueError,'stale presentation'):
                compare_project(Path('test-project'))


if __name__=='__main__':
    unittest.main()
