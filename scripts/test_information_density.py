"""Regression cases for sparse content, whole-page reference fit and deliberate scientific repetition."""
import copy
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from information_density import review_plan
from information_layout import blind_form, check_first_verdict, layout_rows
from reading_review import information_pages, observation_fields, valid_observation, validate_reading_plan
from review_evidence import valid_checklist


class InformationPageTest(unittest.TestCase):
    def setUp(self):
        self.labels = ['Both curves coincide up to 2 ms', 'Treatment peaks earlier, at 4 ms',
                       'Control has the higher peak at 20 MPa', 'Both return to baseline by 12 ms']
        self.slide = {'id': 'result', 'title': 'Stress response', 'content': ['Stress response'],
                      'visuals': ['One labelled stress-time plot'],
                      'reading': [{'question': 'How do the profiles differ?', 'answer': 'Their peaks differ.',
                                   'evidence': [{'visual': 1}], 'details': [
                                       {'answer': a, 'evidence': [{'visual': 1}]} for a in self.labels]}]}
        self.plan = {'slides': [self.slide]}
        self.report = {'information_credit': {'result': [1, 2, 3, 4]}}
        self.rubric = {}
        self.row = {'minimum_facts': 4, 'text': ['Stress response'], 'title': 'Stress response'}
        self.note = {'status': 'passed', 'observation': 'The four separate findings are legible on this chart.',
                     'facts': [{'answer': a, 'anchor': {'region': [.1, .1, .7, .75], 'detail': a}}
                               for a in self.labels]}

    def approve(self):
        return review_plan(self.plan, validate_reading_plan(self.plan), self.report, self.rubric, base=Path.cwd())

    def test_one_question_one_graph_four_observations(self):
        self.assertEqual(self.approve(), {'result': 4})
        self.assertTrue(valid_checklist({'information': self.note}, {'information': self.row}, ('passed',)))
        self.assertEqual(observation_fields(self.row), ('facts',))

    def test_headline_and_one_question_alone_are_insufficient(self):
        del self.slide['reading'][0]['details']
        self.report['information_credit']['result'] = [1]
        self.assertIn('1', validate_reading_plan(self.plan))
        with self.assertRaisesRegex(ValueError, '1 distinct facts credited, 4 required'):
            self.approve()

    def test_all_pages_individually_including_a_thin_second_page(self):
        second = copy.deepcopy(self.slide)
        second['id'] = 'second'
        self.plan['slides'].extend([second, {'id': 'cover', 'reading_role': 'cover'}])
        self.report['information_credit']['second'] = [1, 2]
        self.assertEqual(list(information_pages(self.plan)), ['1', '2'])
        with self.assertRaisesRegex(ValueError, 'second: 2 distinct facts'):
            self.approve()

    def test_must_have_independent_credit_no_duplicate_or_ghost_index(self):
        for credit in ({}, {'result': [1, 1, 2, 3]}, {'result': [1, 2, 3, 5]}, {'result': [True, 2, 3, 4]}):
            with self.subTest(credit=credit), self.assertRaises(ValueError):
                self.report['information_credit'] = credit
                self.approve()
        self.report['information_credit'] = {'result': [1, 2, 3, 4]}
        self.slide['reading'][0]['details'][2]['answer'] = self.labels[0].upper() + '!'
        with self.assertRaisesRegex(ValueError, 'distinct'):
            self.approve()

    def test_discarded_paraphrases_do_not_advance_the_plan(self):
        self.report['information_credit']['result'] = [1, 3, 4]
        with self.assertRaisesRegex(ValueError, '3 distinct facts'):
            self.approve()

    def test_higher_comparable_reference_and_pure_accent(self):
        self.slide['reference_use'] = {'mode': 'adapt', 'pages': ['original']}
        with self.assertRaisesRegex(ValueError, 'assess reference'):
            self.approve()
        self.rubric['information_references'] = {'original': {'facts': ['one','two','three','four','five','six'],
                                   'entry': 'Read the shared diagram first', 'route': 'Compare the two opposing branches'}}
        with self.assertRaisesRegex(ValueError, '6 required'):
            self.approve()
        self.slide['reference_use'].update(scope='accent', scope_basis='Only the title rule was borrowed')
        self.rubric['information_references']['original'] = {'visual_only': 'Only the title rule was borrowed'}
        self.assertEqual(self.approve(), {'result': 4})

    def test_single_result_requires_exact_user_instruction_for_that_page(self):
        text = 'On this slide report only the completion rate among respondents.'
        self.slide['requirements'] = ['rate-only']
        self.slide['content'].append('37/50')
        self.slide['reading'] = [{'question':'What was the completion rate?', 'answer':'74%', 'evidence':[{'copy':2}]}]
        self.report['information_credit']['result'] = [1]
        self.plan['requirements'] = [{'id':'rate-only','origin':'user','scope':'pages','text':text,
                                      'source':'brief','delivery':{'page':'result'}}]
        self.rubric['single_result'] = {'result': {'requirement':'rate-only','quote':text}}
        original = {'rate-only':{'source':'brief','where':'screen','single_result':{'quote':text,'outcome':'completion rate'}}}
        with patch('production_review.load_originals', return_value=original):
            self.assertEqual(self.approve()['result'], 1)
        self.row.update(minimum_facts=1, text=['37/50'])
        self.note['facts'] = [{'answer':'74%', 'anchor':{'quote':'37/50','working':'37 divided by 50'}}]
        self.assertTrue(valid_observation(self.note, self.row))
        self.plan['requirements'][0]['origin'] = 'inferred'
        with self.assertRaisesRegex(ValueError, 'exact user instruction'):
            self.approve()
        self.plan['requirements'][0].update(origin='user', text='Use the provided template.')
        self.rubric['single_result']['result']['quote'] = 'Use the provided template.'
        with self.assertRaisesRegex(ValueError, 'exact user instruction'):
            self.approve()

    def test_quotes_must_be_distinct_visible_and_not_from_title_or_notes(self):
        self.row['text'] += self.labels
        self.note['facts'] = [{'answer': s, 'anchor': {'quote': s}} for s in self.labels]
        self.assertTrue(valid_observation(self.note, self.row))
        for anchor in ({'quote': self.labels[0]}, {'quote':'response'}, {'quote':'Only in notes'},
                       {'region':[-1,0,.5,.3], 'detail':'Point outside'}):
            self.note['facts'][2]['anchor'] = anchor
            self.assertFalse(valid_observation(self.note, self.row))
        self.note['status'] = 'failed'
        self.assertTrue(valid_observation(self.note, self.row))

    def test_blind_matching_and_a_shared_master(self):
        def slide(ref):
            return {'reference_use': {'mode':'direct', 'pages':[ref]}}
        rubric = {'information_references': {'arc': {'entry':'large vessel', 'route':'three anchors following its edge'},
                    'comparison': {'entry':'shared premise', 'route':'alternate diagonally between evidence pairs'},
                    'master': {'entry':'shared premise', 'route':'alternate diagonally between evidence pairs'}}}
        sources = {r:{'sha256':str(i)*64, 'image':'unused'} for i,r in enumerate(rubric['information_references'],1)}
        matches = layout_rows([slide(r) for r in sources], sources, rubric)
        self.assertEqual(matches['comparison']['accepted_choices'], matches['master']['accepted_choices'])
        row = matches['arc']
        location = {'reference_region':[0,0,.6,.8], 'output_region':[0,0,.5,.9]}
        reading = {'choice':'R1','status':'passed','entry':{**location,'observation':'The vessel occupies the large circle.'},
                   'route':{**location,'observation':'The notes follow its edge in sequence.'}}
        self.assertTrue(valid_observation(reading, row))
        for key, bad in [('choice','R2'), ('route',reading['entry']), ('entry',{'observation':'Same green'})]:
            self.assertFalse(valid_observation({**reading,key:bad}, row))
        seq = {'peers':['2','3'],'suggested_peer':None, 'compare_sources':['3']}
        peer = {'status':'passed','peer':'3','relationship':'Aligned data panels for comparison',
                'decision':'purposeful-repeat','source_difference':'Arc around a vessel versus a diagonal.',
                'output_difference':'Shared master fixes the headings; the evidence panels retain distinct internal routes.'}
        self.assertTrue(valid_observation(peer,seq))
        self.assertFalse(valid_observation({**peer,'peer':'2'},seq))
        self.assertFalse(valid_observation({**peer,'output_difference':''},seq))

    def test_blind_form_does_not_reveal_the_answer(self):
        with patch.object(Path, 'is_file', return_value=True):
            root = Path('synthetic-review')
            image = root/'original-named-arc.png'
            opts = {'R1':{'image':str(image),'sha256':'a'*64}}
            rows = {'1':{'screenshot_sha256':'abc','reading_checks':{'layout':{'options':opts,
                    'accepted_choices':['R1'],'source_structure':['arc','route']}}}}
            form = blind_form(root,'html',rows,'reading_checks')
            fields = json.dumps(form)
            for hidden in ('original-named-arc','accepted_choices','source_structure'):
                self.assertNotIn(hidden,fields)
            self.assertIn('choices.png', form['1']['reference_boards'][0])

    def test_open_keyed_checklist_and_record_before_blind_review(self):
        from review_gate import checklist
        from review_evidence import save_observations
        from project_state import digest
        import hashlib
        match = {'source_structure':['large object','along its edge'],'accepted_choices':['R1'],
                 'options':{'R1':{'sha256':'a'*64,'image':'original.png'}}}
        row = {'1':{'screenshot_sha256':'b'*64,'reading_checks':{'layout':match},'reading_author':'maker'}}
        note = {'1':{'reviewer':'external-reader','observation':'I inspected the current projected page.',
                     'screenshot_sha256':'b'*64, 'reading_checks_sha256':digest({'layout':match}),
                     'reading_checks':{'layout':{'status':'passed','observation':'I propose a keyed pass.'}}}}
        raw = json.dumps(note).encode()
        with patch('review_gate.evidence', return_value=row), patch('review_archive.rounds', return_value=[]):
            with self.assertRaisesRegex(ValueError, 'record-layout'):
                checklist(Path('project'),'html')
            with self.assertRaisesRegex(ValueError, 'record-layout'):
                save_observations(Path('project'),'html',row,note,source=raw,reviewer_sha256=hashlib.sha256(raw).hexdigest())
        first = {'reviewer':'external-reader','choice':'R2','status':'passed','entry':{},'route':{}}
        with patch('information_layout.first_read',return_value=first):
            with self.assertRaisesRegex(ValueError,'cannot replace'):
                check_first_verdict(Path('project'),'html','1',row['1'],match,'external-reader',{**first,'choice':'R1'})


if __name__ == '__main__':
    unittest.main()
