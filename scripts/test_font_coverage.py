import unittest
from types import SimpleNamespace
from font_coverage import index_module,explain,compare


def synthetic(text):
    accepted, rejected=[],[]
    for ident,known in enumerate(('AB¹','AB','BC','A')):
        missing=''.join(c for c in dict.fromkeys(text) if c not in known and not c.isspace())
        if missing:
            rejected.append(dict(id=str(ident),missing=missing))
        else:
            accepted.append(ident)
    return accepted,rejected


class FontCoverage(unittest.TestCase):
    def test_count_each_family_once_and_retain_both_roles(self):
        r=compare(synthetic,'A',['B','¹¹'])
        self.assertEqual([4,3,1],[r['all_families'],r['reference_alone'],r['same_face']])
        self.assertEqual(2,r['per_run'][0]['with_reference'])
        self.assertEqual(3,r['gaps'][0]['missing_faces'])
        self.assertEqual(1,r['gaps'][0]['only_gap'])

    def test_no_recommendation_to_remove_combining_marks(self):
        r=compare(synthetic,'',['A\u0301','B\ufe0f'])
        self.assertIn('U+0301',r['shaping_marks'])
        self.assertIn('U+FE0F',r['shaping_marks'])
        self.assertFalse(any(g['character']=='\u0301' for g in r['gaps']))
        with self.assertRaises(ValueError):
            compare(synthetic,'',['   '])

    def test_read_only_from_single_index_and_no_network(self):
        args=SimpleNamespace(lang='zh',category='',weight=400,include_pack=False,
                             text=['林梢','①'],reference_text='近景')
        r=explain(index_module(),args)
        self.assertEqual('single',r['scope'])
        self.assertEqual(r['all_families'],r['same_face']+r['sample_face_gaps'])
        self.assertLessEqual(r['same_face'],r['per_run'][0]['with_reference'])
        self.assertNotIn('winner',r)


if __name__=='__main__':
    unittest.main()
