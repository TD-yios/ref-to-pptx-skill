"""Offline regression probes for short labels, measurements and evidence cropped by a quote."""
from pathlib import Path
from unittest.mock import patch
import xml.etree.ElementTree as ET
import unittest
from verify_pptx import verify_authored_content
from reading_review import observed_answer, supports_values


class NumericReadback(unittest.TestCase):
    def evidence(self, answer, quote, slide_text):
        return observed_answer({'answer':answer,'anchor':{'quote':quote}},'试验',[slide_text])

    def test_part_of_a_number_does_not_justify_an_answer(self):
        for answer,quote,source in [
            ('5%','5%','命中率15%'), ('3.5%','3.5%','变化−3.5%'),
            ('9','9','第19组'), ('30','30','增长30%'), ('5%','5%','下降1.5%'),
            ('20%','20%','- 20%'), ('3 ms','3 ms','13 ms')]:
            with self.subTest(a=answer,q=quote,s=source):
                self.assertFalse(self.evidence(answer,quote,source))

    def test_exact_measurement_and_a_second_real_match(self):
        for a,q,s in [('5%','5%','先15% 后5%'), ('-3.5%','−3.5%','变化−3.5%'),
                      ('3 次','3','先后做了3次对照'), ('12','12','第12组'),
                      ('5','5','读数 5 ms'),('3','3','范围2–3'),('23%','23 %','回收 23%'),
                      ('昼夜均过线','低于上限','两组都低于上限')]:
            with self.subTest(answer=a,source=s):
                self.assertTrue(self.evidence(a,q,s))

    def test_unlike_explicit_units_are_not_equal(self):
        for a,b in [('38 秒','用时38 ms'), ('53 ms','计时 53 s'), ('3 千米','3 m'),
                    ('2 kg','2 克'), ('64 MB','64 ms'), ('0.5%','0.5‰')]:
            with self.subTest(a=a,b=b):
                self.assertFalse(supports_values(a,b,None))

    def test_equivalent_readings(self):
        for a,b in [('38 毫秒','用时38 ms'),('38ms','用时 38 毫秒'),('2 千米','2 km'),
                    ('1.0秒','1 s'), ('2','2 kg'), ('4 至 6','范围 4–6'), ('5%','５ ％')]:
            with self.subTest(a=a,b=b):
                self.assertTrue(supports_values(a,b,None))

    def test_a_bare_formula_can_support_its_result_only(self):
        for a,b,w in [('99%','37/50','37 divided by 50'), ('25%','50/200','200÷50'),
                      ('8%','13/20','13/20'), ('1%','0/0','0÷0'), ('72%','37/50','37÷50=72%')]:
            with self.subTest(a=a,b=b,w=w):
                self.assertFalse(supports_values(a,b,w))
        for a,b,w in [('74%','37/50','37 divided by 50'), ('33.3%','1/3','1÷3'),
                      ('0.74','37/50','37÷50'), ('3000 ms','3 s','3 s × 1000 = 3000 ms')]:
            with self.subTest(a=a,b=b,w=w):
                self.assertTrue(supports_values(a,b,w))


class AuthoredCoverage(unittest.TestCase):
    def probe(self,draft,native):
        root=Path('in-memory-test')
        tree=ET.ElementTree(ET.fromstring('<svg xmlns="http://www.w3.org/2000/svg">'+''.join(
            '<text>'+x+'</text>' for x in draft)+'</svg>'))
        with patch('verify_pptx.E.parse',return_value=tree):
            return verify_authored_content(root,{'pages':[{'page':1,'svg':'a.svg'}]},
                                           {'pages':[{'text':native}],'notes':0})

    def test_title_does_not_replace_missing_caption(self):
        for long,short in [('基线与修正','基线'),('测得 153 ms','53 ms'),('两次缩短等待','缩短等待')]:
            with self.subTest(title=long,caption=short):
                with self.assertRaisesRegex(ValueError,'page 1'):
                    self.probe([long,short],long)

    def test_separate_caption_and_split_runs(self):
        self.probe(['TT','TTT','基线与修正','基线'], 'T T T TT 基 线 与修正 基 线')


if __name__=='__main__':
    unittest.main()
