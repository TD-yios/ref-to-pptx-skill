"""Cover text-led slides, chart-led pages, and previously unchecked local edits."""
import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from project_state import read, save
from reading_review import observation_fields, valid_observation
from supporting_copy import attach, planned, register, review_outline


class SupportingCopyTest(unittest.TestCase):
    def setUp(self):
        self.pages = {'3': {'id': 'compare', 'title': 'See the difference',
                            'reference_use': {'mode': 'direct', 'pages': ['spread']},
                            'content': ['See the difference', 'The gap reveals the dark ground.',
                                        'The fine line stops at the edge.']}}
        self.rule = {'basis': 'Two crop-and-caption pairs on the supplied reference.',
                     'groups': {'gap': 'Tell the viewer how to see through it.', 'edge': 'Locate the end of the scored line.'}}
        self.rubric = {'supporting_copy': {'ref:spread': self.rule}}
        self.credit = {'supporting_copy_credit': {'compare': {
            'gap': {'copy': 2, 'quote': 'reveals the dark ground'}, 'edge': {'copy': 3, 'quote': 'stops at the edge'}}}}
        self.row = {**planned(self.pages, self.rubric)['3'], 'title': self.pages['3']['title'],
                    'text': self.pages['3']['content']}
        self.note = {'status': 'passed', 'hierarchy': 'The lead sits above two close-up captions.',
                     'comparison': 'Both captions identify a different feature that the reference asks us to inspect.',
                     'readback': {
                         'gap': {'where': 'below left crop', 'quote': 'reveals the dark ground', 'adds': 'The gap opens through the object.'},
                         'edge': {'where': 'right of the ridge', 'quote': 'stops at the edge', 'adds': 'The mark ends before the boundary.'}}}

    def test_reference_groups_override_by_page_and_figure_led_science(self):
        rule = review_outline(self.pages, self.rubric, self.credit)
        self.assertEqual(rule['3']['jobs'], self.rule['groups'])
        row = {**self.row, **rule['3']}
        self.assertTrue(valid_observation(self.note, row))
        wrong = copy.deepcopy(self.note)
        wrong['readback']['gap']['quote'] = 'The fine line'
        self.assertFalse(valid_observation(wrong, row))
        rubric = {'supporting_copy': {'page:compare': {'basis': 'Two stress curves with a shared scale',
                  'figure_led': 'Compare peak height and where the curves separate along the time axis.'}}}
        self.assertEqual(review_outline(self.pages, rubric, {}), {})
        with self.assertRaisesRegex(ValueError, 'compare'):
            planned(self.pages, {})
        self.assertEqual(planned({}, {}), {})

    def test_real_outline_passages_required_before_layout(self):
        for index, quote in [(1, 'See the difference'), (2, 'reveals the dark ground'), (3, 'in the notes')]:
            receipt = copy.deepcopy(self.credit)
            receipt['supporting_copy_credit']['compare']['edge'] = {'copy': index, 'quote': quote}
            with self.subTest(quote=quote), self.assertRaises(ValueError):
                review_outline(self.pages, self.rubric, receipt)
        self.credit['supporting_copy_credit']['compare'].pop('edge')
        with self.assertRaises(ValueError):
            review_outline(self.pages, self.rubric, self.credit)

    def test_projection_requires_located_unique_explanations_and_hierarchy(self):
        self.assertEqual(observation_fields(self.row), ('readback', 'hierarchy', 'comparison'))
        self.assertTrue(valid_observation(self.note, self.row))
        for patch_item in ({'quote': 'See the'}, {'quote': 'reveals the dark ground'}, {'quote': 'notes only'},
                           {'where': ''}, {'adds': 'The gap opens through the object.'}):
            note = copy.deepcopy(self.note)
            note['readback']['edge'].update(patch_item)
            with self.subTest(patch_item=patch_item):
                self.assertFalse(valid_observation(note, self.row))
        for missing in ('hierarchy', 'comparison', 'readback'):
            note = self.note.copy()
            del note[missing]
            self.assertFalse(valid_observation(note, self.row))
        self.assertTrue(valid_observation({'status': 'failed'}, self.row))

    def test_local_scope_binds_original_and_keeps_other_pages(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            save(root / 'build.json', {'pages': [{'page': 1, 'id': 'keep'}, {'page': 2, 'id': 'compare',
                                         'name': 'See the difference', 'svg': 'slide.svg'}]})
            (root / 'slide.svg').write_text('<svg xmlns="http://www.w3.org/2000/svg"><text>Visible explanation</text></svg>')
            (root / 'ref.png').write_bytes(b'local reference')
            save(root / 'delivery-report.json', {'status': 'passed'})
            scope = {'author': 'slide maker', 'pages': {'compare': {**self.rule, 'reference': 'ref.png'}}}
            file = root / 'scope.json'
            save(file, scope)
            with patch('project_state.verify_manifest', side_effect=lambda r: read(r / 'build.json')):
                self.assertEqual(register(root, file), ['compare'])
                self.assertEqual(read(root / 'delivery-report.json')['status'], 'pending')
                build = read(root / 'build.json')
                rows = {'1': {'screenshot_sha256': 'one'}, '2': {'screenshot_sha256': 'two'}}
                attach(root, 'html', build, rows, {})
                self.assertNotIn('reading_checks', rows['1'])
                active = rows['2']['reading_checks']['supporting-copy-revision']
                self.assertEqual(active['text'], ['Visible explanation'])
                self.assertEqual(rows['2']['reading_author'], 'slide maker')
                Path(active['reference_image']).write_bytes(b'changed reference')
                with self.assertRaisesRegex(ValueError, 'changed'):
                    attach(root, 'html', build, rows, {})
                scope['pages']['ghost'] = self.rule
                save(file, scope)
                with self.assertRaisesRegex(ValueError, 'ghost'):
                    register(root, file)
                self.assertEqual(read(root / 'build.json'), build)
