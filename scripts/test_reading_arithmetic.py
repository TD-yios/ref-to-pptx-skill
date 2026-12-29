"""Targeted checks for readouts and written two-operand calculations."""
import unittest
from reading_review import includes_quote,numeric_tokens,supports_values


class ReadoutArithmetic(unittest.TestCase):
    def check(self,expected,rows):
        for a,b,w in rows:
            with self.subTest(a=a,b=b,w=w):
                self.assertIs(supports_values(a,b,w),expected)

    def test_same_unit_aliases(self):
        for a,b in [('毫升','mL'),('mg','毫克'),('µm','微米'),('平方米','m²'),('μs','微秒'),('m/s²','米/秒²'),
                    ('MPa','兆帕'),('℃','摄氏度'),('千瓦','kW'),('赫兹','Hz'),('分贝','dB'),('毫克/升','mg/L')]:
            self.assertEqual(numeric_tokens('8'+a),numeric_tokens('读数（'+b+'）8'))
        self.assertTrue(supports_values('由 1 升至 2','从 1 到 2',None))

    def test_quoted_edges_are_not_units(self):
        for fragment,source in [('3 m','3 ms'),('3 米','3 米/秒'),('3 m','3 m²'),('2','米/秒²'),
                                ('30 mW','30 MW'),('3 mm','3 mm/s'),('7 kPa','7 kPa/s')]:
            self.assertFalse(includes_quote(fragment,source))
        for fragment,source in [('5','5 ms'),('2 ml','2 mL'),('3 m','3 ms，另有 3 m'),
                                ('3 m²','长度3 m，面积3 m²'),('负载 2 MW','负载 2 MW')]:
            self.assertTrue(includes_quote(fragment,source))

    def test_flow_area_and_rate_are_not_plain_volume(self):
        for literal,unit in [('5 L/(m²·d)','L/m2/d'),('5 L·m⁻²','L/m2'),
                             ('5 L · m⁻² · d⁻¹','L/m2/d'),('5 L/m²','L/m2'),
                             ('5 L / min','L/min'),('5 L/(平方米·日)','L/m2/d')]:
            self.assertEqual(numeric_tokens(literal),{(5,unit)})
            self.assertTrue(includes_quote(literal,literal))
            self.assertFalse(includes_quote('5 L',literal))
            self.assertFalse(supports_values('5 L',literal,None))
        self.assertTrue(supports_values('5 升/分钟','5 L/min',None))
        self.assertTrue(supports_values('5 L·m⁻²·d⁻¹','5 L/(m²·d)',None))
        self.assertFalse(supports_values('5 L·m⁻²','5 L/(m²·d)',None))
        self.assertEqual(numeric_tokens('日通量（L·m⁻²·d⁻¹）5'),{(5,'L/m2/d')})

    def test_limits_at_the_cut(self):
        for fragment,source in [('超过 5','不超过 5'),('5%','至少 5%'),('6','≤6'),('1s','时限 >= 1s')]:
            self.assertFalse(includes_quote(fragment,source))
        for fragment,source in [('不超过5','不超过 5'),('5','不超过5；实测5'),('6','4 -> 6'),('3','数值 2–3')]:
            self.assertTrue(includes_quote(fragment,source))
        self.check(True,[('不小于 3 ms','≥3 毫秒',None),('至多 4','≤4',None),('不超过 5%','<=5%',None)])
        self.check(True,[('实测不超过 3 ms','实测<3 毫秒',None)])
        self.check(False,[('阈值不超过 3 ms','<3 毫秒',None),('高于 3','≥3',None),('小于 5%','>5%',None)])

    def test_different_units(self):
        for a,b in [('升','mL'),('g','毫克'),('微米','mm'),('MPa','Pa'),('摄氏度','K'),('m','m²'),('m/s','m/s²'),
                    ('W','kW'),('m','m/s'),('kg','kg/L'),('m²','m³'),('Hz','dB'),('MPa','MPa/s')]:
            self.assertFalse(supports_values('读数是8'+a,'原始值（'+b+'）8',None))
            self.assertFalse(supports_values('读数是8'+a,'原始值8'+b,None))

    def test_sums(self):
        self.check(True,[('合计 33','18、15','18+15=33'),('差 3 ms','18ms、15ms','18−15=3ms'),
                        ('差 3 ms','18 与 15 毫秒','18-15=3ms'),('差 3 ms','耗时（ms）18、15','18ms-15ms=3ms'),
                        ('差 3 ms','18 ms和15 ms','18-15=3'),('偏移 −3 mm','15 mm、18 mm','15-18=−3 mm'),
                        ('两者存在差距','15 mm、18 mm','18-15=3mm'),
                        ('差 0 秒','均为 15 s','15s−15s=0秒'),('差 0.2 ℃','0.3、0.1 摄氏度','0.3-0.1=0.2。'),
                        ('合计 0.2 kPa','0.3 kPa、−0.1 kPa','0.3+(-0.1)=0.2 kPa'),
                        ('多 23','1,525、1,502','1,525-1,502=23')])

    def test_bad_inputs_results_or_units(self):
        self.check(False,[('差 4','18、15','18 - 14 = 4'),('差 3','18、15','15−18=3'),
                          ('差 3','18、15','18−15=4'),('差 3 ms','18 s、15 ms','18-15=3 ms'),
                          ('差 3 ms','18、15','18-15=3ms'),('差 3 ms','18 ms、15 ms','18−15=3秒'),
                          ('差 3','18、15','18+15=3'),('偏移 1.5','-0.5 与 2','−0.5−(2)=1.5'),
                          ('总计 20','有 10 和 15','10+15=20'),('差 18','18 与 15','18-15=18')])

    def test_points_and_relative_change(self):
        self.check(True,[('差 5 个百分点','55%、50%','55% - 50% = 5 个百分点'),
                         ('合计 40%','25% 与 15%','25%+15%=40%'),
                         ('降到 50%','55%，下降 5 个百分点','55%-5个百分点=50%'),
                         ('相对增幅 10%','55%、50%','(55%-50%)÷50%=10%')])
        self.check(False,[('相对增长 5%','55%、50%','55% - 50% = 5%'),
                          ('相差 4 个百分点','55%、50%','55%-50%=4个百分点')])

    def test_relative_change_checks_written_result_source_and_denominator(self):
        self.check(True,[('增幅 10%','55% 与 50%','(55%-50%)/50%=10%'),
                         ('变化 −25%','量 6 ml、8 ml','(6 mL-8 mL)/8 mL × 100%=−25%'),
                         ('相对变化 33.3%','4 和 3','(4 - 3) ÷ 3 ≈ 0.333'),
                         ('相对变化 0%','两项都是 5','(5-5)/5=0%')])
        self.check(False,[('增幅 12%','55% 与 50%','(55%-50%)/50%=12%'),
                          ('增幅 10%','55% 与 50%','(55%-50%)/0%=10%'),
                          ('增幅 10%','55% 与 50%','(56%-51%)/50%=10%'),
                          ('增幅 10%','55% 与 50%','(55%-50%)/50%=0.12'),
                          ('增幅 10%','55% 与 50%','(55%-50%)/50%=10个百分点'),
                          ('相对变化 20%','6 秒，5 毫秒','(6-5)/5=20%')])
