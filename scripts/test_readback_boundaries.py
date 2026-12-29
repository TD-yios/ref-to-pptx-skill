"""Evidence must support the measurement, its precision and any written result."""
import unittest

from production_policy import recorded
from reading_review import observed_answer, supports_values


class EvidenceBoundaries(unittest.TestCase):
    def check(self, expected, cases):
        for a, s, w in cases:
            with self.subTest(answer=a,source=s,working=w):
                self.assertIs(supports_values(a,s,w),expected)

    def test_conflicting_ratio_steps(self):
        self.check(False,[
            ('74%','37/50','37÷50=99%'),
            ('74%','37/50','37/50=74'),
            ('33.3%','1/3','1/3≈3.33%'),
            ('74%','37/50','37÷50×100%=71%'),
            ('74%','37/50','37÷50×100%=74‰'),
            ('74%','37/50','37÷50=0.47'),
            ('74%','37/50','37÷50×1000‰=72%'),
            ('74%','37/50','17÷50=74%.')])

    def test_matching_at_the_precision_shown(self):
        self.check(True,[
            ('74%','命中 37 组，共 50 组','37÷50=0.74'),
            ('74%','37/50','37÷50×100%=74%'),
            ('0.74','37/50','37÷50等于74%'),
            ('33.3%','1/3','1/3≈0.333'),
            ('33.3%','1/3','1/3≈33%'),
            ('33.3%','1/3','1 ÷ 3 × 100% ≈ 33.33%'),
            ('740‰','37/50','37÷50×1000‰=740‰')])

    def test_common_unit_qualifiers(self):
        self.check(True,[
            ('38 ms','响应时间（ms） 38',None),
            ('38 毫秒','耗时 / ms：38',None),
            ('3 kg','重量（千克） 3',None),
            ('5%','占比（%）为 5',None),
            ('3.2 s','用时(秒) 3.2',None),
            ('3 ms','纯数字 3', '轴单位为 ms，3 即 3 ms')])
        self.check(False,[
            ('38 s','耗时（ms）38',None),
            ('38 s','耗时（ms）38，时长（s）0.038',None),
            ('38 ms','耗时（ms）为 38 s',None),
            ('3 kg','第3组',None)])

    def test_scientific_notation(self):
        self.check(True,[('0.001','1e-3',None), ('2 ms','2.0E+00 ms',None),
                         ('-0.002','-2E−3',None),('0.3%','3e-1%',None)])
        self.check(False,[('1','1e-3',None),('1e3','1e-3',None),('2 s','2e-3 s',None)])

    def test_do_not_clip_an_exponent_or_a_percent_range(self):
        for q,s in [('1','1e-3'),('3','1e-3'),('3%','−3%'),('5%','15%–25%')]:
            with self.subTest(q=q,s=s):
                self.assertFalse(observed_answer(dict(answer=q,anchor=dict(quote=q)),'图例',[s]))

    def test_bad_evidence_is_rejected_without_losing_author_feedback(self):
        self.assertFalse(observed_answer(dict(answer='完成',anchor={'quote':None}),'题名',['完成']))
        for marker in ['－－','·','/','※','「待补」','[TBD]','待核实','________']:
            with self.subTest(marker=marker):
                self.assertFalse(recorded(marker))
        self.assertTrue(recorded('“现状待核实”是原始访谈中的保留意见'))
        self.assertTrue(recorded('第3行与第2行同级，左边距相同'))


if __name__=='__main__':
    unittest.main()
