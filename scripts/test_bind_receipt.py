"""Regression checks for transcribing original content decisions."""
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from bind_receipt import bind
from production_review import matches_original, scored_evidence
from review_archive import sha_bytes


def encode(obj):
    return json.dumps(obj, ensure_ascii=False).encode('utf-8-sig')


class ReviewBindings(unittest.TestCase):
    def setUp(self):
        self.stage = 'reference-study'
        self.study = b'Original source description'
        self.criteria = {'minimum': 80, 'stage': self.stage, 'reviewer': 'reader-4',
                         'items': {'eye': {'weight': 1, 'critical': True, 'criterion': 'read the mark'}}}
        self.report = {'reviewer': 'reader-4', 'minimum': 80, 'stage': self.stage, 'score': 80, 'issues': [],
                       'items': [{'id': 'eye', 'weight': 1, 'critical': True, 'score': 4, 'evidence': 'edge visible',
                                  'locator': 'left caption', 'test': 'read final character'}],
                       'artifact_sha256': sha_bytes(self.study)}
        self.plan = {'brief': {}, 'slides': [{'id': 'a'}],
                     'content_intake': {'review_protocol': 'independent-v1', 'author': 'maker',
                                        'reference_study': {'file': 'study.md', 'sha256': sha_bytes(self.study)}}}

    def check(self, output=None):
        report = dict(self.report, rubric_sha256=sha_bytes(encode(self.criteria)))
        virtual = {'score.json': encode(report), 'criteria.json': encode(self.criteria), 'study.md': self.study}
        # Use an existing path for resolve(strict=True). No writes or temporary files.
        read_real = Path.read_bytes
        with patch('bind_receipt.load', return_value=self.plan), patch.object(
                Path, 'read_bytes', lambda p: virtual[p.name] if p.name in virtual else read_real(p)):
            return bind(Path(__file__), self.stage, 'score.json', 'criteria.json', output)

    def test_no_approval(self):
        result = self.check()
        self.assertFalse(result['archived'])
        self.assertEqual(result['action'], 'file-check-only')
        self.assertEqual(self.plan['content_intake']['reference_study']['review']['items'], self.report['items'])

    def test_preserve_returned(self):
        self.report.update(issues=['Show the left edge of the letter.'], score=60)
        self.report['items'][0]['score'] = 3
        self.assertEqual(self.check()['issues'], self.report['issues'])

    def test_low_grade_requires_reasons(self):
        self.report.update(score=60)
        self.report['items'][0]['score'] = 3
        with self.assertRaisesRegex(ValueError, 'required corrections'):
            self.check()

    def test_mismatched_stage(self):
        self.report['stage'] = 'research'
        with self.assertRaisesRegex(ValueError, 'different review stage'):
            self.check()

    def test_mismatched_workflow(self):
        self.report['workflow_sha256'] = '0'*64
        with self.assertRaisesRegex(ValueError, 'workflow_sha256'):
            self.check()

    def test_draft_conflict(self):
        self.report['draft_sha256'] = '0'*64
        with self.assertRaisesRegex(ValueError, 'exact version'):
            self.check()

    def test_rubric_is_typed(self):
        for name, value in [('weight', True), ('critical', 1)]:
            with self.subTest(field=name), patch.dict(self.criteria['items']['eye'], {name: value}):
                with self.assertRaisesRegex(ValueError, 'weight or critical'):
                    self.check()

    def test_receipt_is_typed(self):
        self.assertTrue(matches_original([{'v':1.0}], [{'v':1}]))
        self.assertFalse(matches_original([{'v':1.0}], [{'v':True}]))
        self.assertFalse(matches_original(False, 0))
        self.assertFalse(matches_original(1, '1'))
        self.assertFalse(matches_original([{'v':1}], [{'v':1,'z':0}]))
        original = json.loads(encode(self.report))
        original['items'][0]['weight'] = True
        with self.assertRaisesRegex(ValueError, 'differ at items'):
            scored_evidence(self.report, encode(original))

    def test_report_author(self):
        self.report['reviewer'] = 'MAKER'
        with self.assertRaisesRegex(ValueError, 'differ'):
            self.check()

    def test_source_change(self):
        self.study = b'A revision'
        with self.assertRaisesRegex(ValueError, 'source changed'):
            self.check()

    def test_boolean_total(self):
        self.report['score'] = True
        with self.assertRaisesRegex(ValueError, 'numeric total'):
            self.check()

    def test_protect_other_directories(self):
        with self.assertRaisesRegex(ValueError, 'same directory'):
            self.check(Path(__file__).resolve().parents[1]/'elsewhere.json')


if __name__ == '__main__':
    unittest.main()
