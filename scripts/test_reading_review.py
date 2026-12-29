"""Regression tests for substantive information pages and purposeful repeated layouts."""
import unittest

from reading_review import (closest_peer, information_pages, reader_questions, validate_reading_plan,
                            valid_observation)


class ReadingReviewTest(unittest.TestCase):
    def setUp(self):
        self.slide = {'id': 'result', 'title': 'Completion was 74%', 'content': ['Completion was 74%', '37/50'],
                      'visuals': ['labelled plot'], 'reading': [{'question': 'How many completed?',
                      'answer': 'Completion was 74%', 'evidence': [{'visual': 1}]}]}
        self.plan = {'slides': [self.slide]}
        self.task = {'question': 'How many completed?', 'basis': 'Study brief, endpoint',
                     'pass_if': 'A reader can identify the numerator and denominator.'}
        self.row = {**self.task, 'text': self.slide['content'], 'title': self.slide['title']}

    def test_conclusion_title_can_have_independent_support(self):
        self.assertIn('1', validate_reading_plan(self.plan))
        self.assertTrue(valid_observation({'status': 'passed', 'answer': self.slide['title'],
            'anchor': {'quote': '37/50', 'working': '37 divided by 50 is 74%.'}}, self.row))
        self.assertFalse(valid_observation({'status': 'passed', 'answer': self.slide['title'],
            'anchor': {'quote': self.slide['title']}}, self.row))

    def test_no_notes_or_unrelated_number(self):
        for quote in ('available only in notes', 'Completion', '37/50'):
            self.assertFalse(valid_observation({'status': 'passed', 'answer': 'There were 2498 samples.',
                'anchor': {'quote': quote}}, self.row))
        self.slide['reading'][0]['evidence'] = [{'notes': 1}]
        with self.assertRaisesRegex(ValueError, 'on this slide'):
            validate_reading_plan(self.plan)

    def test_readable_image_only_evidence(self):
        self.assertTrue(valid_observation({'status': 'passed', 'answer': 'The treated peak occurs earlier.',
            'anchor': {'region': [.12, .23, .45, .38], 'detail': 'The treated peak is left of the control peak.'}}, self.row))
        self.assertFalse(valid_observation({'status': 'passed', 'answer': 'Earlier peak.',
            'anchor': {'region': [.88, .23, .45, .38], 'detail': 'The treated peak.'}}, self.row))

    def test_original_task_survives_relabelling(self):
        self.assertTrue(reader_questions(information_pages(self.plan), {'reading_map': {'result': ['coverage']}},
                                         {'reading_tasks': {'coverage': self.task}}))
        pages = information_pages({'slides': [{'id': 'intro', 'reading_role': 'transition'}]})
        self.assertFalse(reader_questions(pages, {}, {}))
        with self.assertRaisesRegex(ValueError, 'no information page'):
            reader_questions(pages, {}, {'reading_tasks': {'coverage': self.task}})

    def test_equal_frames_with_an_extra_small_mark(self):
        a = [(.30, .73, .19), (.55, .74, .19), (.8, .74, .19), (.55, .32, .50)]
        layouts = {'2': a, '4': [(x+.01, y, s) for x, y, s in a] + [(.95, .15, .08)]}
        self.assertEqual(closest_peer(layouts, '2'), '4')
        self.assertEqual(closest_peer(layouts, '4'), '2')

    def test_template_comparison_and_reviewer_choice(self):
        row = {'peers': ['3', '8'], 'suggested_peer': '3', 'screens_digest': 'test'}
        note = {'status': 'passed', 'peer': '8', 'decision': 'purposeful-repeat',
                'relationship': 'Both plots use the same axes for the same cohort at two dates.'}
        self.assertFalse(valid_observation(note, row))
        self.assertFalse(valid_observation({**note, 'suggestion_observation': '。'}, row))
        self.assertTrue(valid_observation({**note, 'suggestion_observation':
            'Page 3 has the same figure frames but shows a different cohort.'}, row))
        self.assertTrue(valid_observation({'status': 'failed'}, row))


if __name__ == '__main__':
    unittest.main()
