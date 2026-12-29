"""Regressions for information slides that passed on content and failed in projection."""
import copy
import hashlib
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

from PIL import Image, ImageFont, ImageDraw
from font_trials import validate_trials
from reading_review import observation_fields, valid_observation
from visual_finish import evidence, repeated_axis


def temporary_file(test, suffix):
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as handle:
        path = Path(handle.name)
    test.addCleanup(path.unlink)
    return path


class ProjectionTests(unittest.TestCase):
    def setUp(self):
        self.path = temporary_file(self, '.png')
        picture = Image.new('RGB', (240, 140), 'ivory')
        ImageDraw.Draw(picture).rectangle((120, 0, 239, 139), fill='#52796f')
        picture.save(self.path)
        svg = ET.fromstring('<svg xmlns="http://www.w3.org/2000/svg"><text id="p3-a">① 馆藏</text>'
                            '<text id="p3-b">② 出土</text><image id="p3-photo"/></svg>')
        boxes = {'p3-a': {'x':20,'y':60,'w':30,'h':12,'baseline':70},
                 'p3-b': {'x':142,'y':60,'w':30,'h':12,'baseline':70},
                 'p3-photo': {'x':60,'y':45,'w':60,'h':40}}
        self.row = evidence({'id':'a','reference_use':{'mode':'adapt','pages':['R3']}}, svg, boxes,
                            {'rules':[{'kind':'align','items':['p3-a','p3-b'],'edge':'baseline'}]},
                            '3', self.path, [240,140])
        self.note = {'status':'passed',
                     'alignment':{'mode':'aligned','edge':'baseline','ids':['a','b'],'positions':[.5,.5],
                                  'region':[.05,.38,.8,.18],'observation':'两栏小题共享同一条线'},
                     'lettering':{'id':'a','sample':'馆藏','region':[.08,.4,.15,.14],'observation':'藏字末笔在投影上清楚'},
                     'background':{'mode':'colour-fields','points':[[.1,.1],[.8,.1]],'observation':'左右展区深浅分明'},
                     'composition':{'regions':[[.02,.2,.4,.5],[.6,.2,.38,.5]],'reference_regions':[[0,.1,.4,.7],[.6,.2,.35,.6]],
                                    'relationship':'两侧展区的图签随实物位置排列','effect':'便于比较出土和馆藏地点'}}

    def test_complete_projection_readback(self):
        self.assertEqual(set(observation_fields(self.row)), {'alignment','lettering','background','composition'})
        self.assertTrue(valid_observation(self.note, self.row))

    def test_misaligned_printed_peers(self):
        self.note['alignment']['positions'][1] += .02
        self.assertFalse(valid_observation(self.note, self.row))

    def test_silent_omission_of_parallel_captions(self):
        self.row['aligned_groups'] = []
        self.note['alignment'].update(mode='no-peers', basis='只有单独图注')
        self.assertFalse(valid_observation(self.note, self.row))

    def test_documented_staggered_labels(self):
        self.note['alignment'].update(mode='intentional-offset',basis='原图两签贴在各自不同高的图像下沿',
                                      attachments=[[.05,.2,.3,.4],[.55,.25,.3,.45]])
        self.assertTrue(valid_observation(self.note, self.row))

    def test_flat_colour_even_when_called_a_gradient(self):
        Image.new('RGB', (240,140),'ivory').save(self.path)
        self.assertFalse(valid_observation(self.note, self.row))

    def test_accent_on_photo_is_not_background(self):
        self.note['background']['points'][0] = [.4,.45]
        self.assertFalse(valid_observation(self.note, self.row))

    def test_mandatory_template_master(self):
        self.row['flat_basis'] = {'kind':'template','locator':'指定内容母版第2页','requirement':'正文使用纯白底'}
        self.note['background'] = {'mode':'flat','confirmed_basis':'正文母版第2页','observation':'放映时正文区域沿用白色'}
        self.assertTrue(valid_observation(self.note, self.row))
        self.row['flat_basis'] = None
        self.assertFalse(valid_observation(self.note, self.row))

    def test_report_names_actual_glyphs(self):
        self.note['lettering']['sample'] = '没有上屏的句子'
        self.assertFalse(valid_observation(self.note, self.row))

    def test_correct_title_pointing_at_empty_margin(self):
        self.note['lettering']['region'] = [.77,.94,.13,.04]
        self.assertFalse(valid_observation(self.note, self.row))

    def test_single_paragraph_split_into_native_lines(self):
        boxes = [dict(x=50,y=50+n*34,w=380,h=26) for n in range(6)]
        self.assertFalse(repeated_axis(boxes))

    def test_composition_needs_original_regions(self):
        del self.note['composition']['reference_regions']
        self.assertFalse(valid_observation(self.note, self.row))
        self.row['reference'] = None
        self.assertTrue(valid_observation(self.note, self.row))

    def test_failed_review_can_be_filed(self):
        self.assertTrue(valid_observation({'status':'failed'}, self.row))


class FontFileTests(unittest.TestCase):
    def setUp(self):
        board = temporary_file(self, '.png')
        self.base = board.parent
        Image.new('RGB',(24,24),'white').save(board)
        self.a = {'family':'A','source':'https://example.org/font','observation':'tested on real type'}
        self.trial = {'mode':'compared','family':'A','sample':'Real text','effect':'legible at projected size',
                      'decision':'test on this caption','board':board.name,
                      'board_sha256':hashlib.sha256(board.read_bytes()).hexdigest(),
                      'candidates':[self.a,{'family':'B','source':'local','observation':'narrower counters'}]}
        self.plan = {'font_trials':{'body':self.trial}}

    def test_website_only_cannot_pass_new_font_comparison(self):
        validate_trials(self.plan, self.base)
        with self.assertRaisesRegex(ValueError,'download or reuse'):
            validate_trials(self.plan, self.base, acquired=True)

    def test_opens_fingerprinted_desktop_font(self):
        physical = ImageFont.load_default(size=20)
        font_bytes = getattr(physical, 'font_bytes', None)
        if not font_bytes:
            self.skipTest('Pillow has no bundled test font')
        file = temporary_file(self, '.ttf')
        file.write_bytes(font_bytes)
        self.trial['family'] = self.a['family'] = physical.getname()[0]
        self.a.update(file=file.name,sha256=hashlib.sha256(font_bytes).hexdigest(),license='bundled test fixture')
        self.assertIsNotNone(validate_trials(self.plan,self.base,acquired=True))
        for case in ('wrong-bytes','wrong-family','missing-glyph'):
            with self.subTest(case=case):
                plan = copy.deepcopy(self.plan)
                trial = plan['font_trials']['body']
                if case == 'wrong-bytes':
                    trial['candidates'][0]['sha256'] = '0'*64
                elif case == 'wrong-family':
                    trial['candidates'][0]['family'] = trial['family'] = 'An unrelated typeface'
                else:
                    trial['sample'] = '僊'
                with self.assertRaises(ValueError):
                    validate_trials(plan, self.base, acquired=True)


if __name__ == '__main__':
    unittest.main()
