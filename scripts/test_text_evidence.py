"""Only distinct explanations can support multiple small-copy jobs."""
import unittest
from information_density import planned_facts, primary_reference
from reading_review import observed_answer, reader_questions, validate_reading_plan
from supporting_copy import nested_passage, planned, observed, review_outline


class PassageTests(unittest.TestCase):
    def setUp(self):
        self.first = '最上一横向下收笔'
        self.second = '向下收笔'
        self.pages = {'1': {'id': 'p', 'content': [self.first], 'title': '笔画观察'}}
        self.rule = {'basis': '两种定位方式', 'groups': {'a': '找到第一笔', 'b': '看末端的方向'}}
        self.rubric = {'supporting_copy': {'page:p': self.rule}}
        self.credits = {'supporting_copy_credit': {'p': {'a': {'copy':1, 'quote': self.first},
                                                        'b': {'copy':1, 'quote': self.second}}}}
        self.row = {'jobs': self.rule['groups'], 'title': '笔画观察', 'text': [self.first]}
        self.report = {'status':'passed', 'comparison':'两段对应图中的起点和折笔', 'hierarchy':'上重下轻',
                       'readback': {'a': {'where':'左栏', 'adds':'找第一个位置', 'quote':self.first},
                                    'b': {'where':'右栏', 'adds':'沿折笔往下看', 'quote':self.second}}}

    def test_single_quoted_passage_has_one_job(self):
        with self.assertRaisesRegex(ValueError, 'reuses'):
            review_outline(self.pages, self.rubric, self.credits)
        self.assertFalse(observed(self.report, self.row))

    def test_other_occurrence_same_paragraph(self):
        for text in [self.second + '。' + self.first, self.first + '。' + self.second]:
            self.pages['1']['content'] = self.row['text'] = [text]
            self.assertTrue(review_outline(self.pages, self.rubric, self.credits))
            self.assertTrue(observed(self.report, self.row))

    def test_other_occurrence_different_paragraph(self):
        self.pages['1']['content'] = self.row['text'] = [self.first, '这笔同样'+self.second]
        self.credits['supporting_copy_credit']['p']['b']['copy'] = 2
        self.assertTrue(review_outline(self.pages, self.rubric, self.credits))
        self.assertTrue(observed(self.report, self.row))

    def test_multiple_containers(self):
        self.assertEqual(nested_passage({'a':'折笔', 'b':'看折笔', 'c':'折笔向下'}, ['看折笔', '折笔向下']), 'a')

    def test_partial_overlap_allowed(self):
        self.assertIsNone(nested_passage({'a':'看左边', 'b':'左边有一横'}, ['看左边有一横']))

    def test_short_labels_not_blocked_by_length(self):
        self.assertIsNone(nested_passage({'a':'上', 'b':'下'}, ['上下']))

    def test_undefined_chart_role(self):
        for basis, reason in [('待定','线型不同'),('曲线图','待核实'),('图中能读出','ＴＢＤ')]:
            self.rubric['supporting_copy']['page:p'] = {'basis':basis, 'figure_led':reason}
            with self.assertRaises(ValueError):
                planned(self.pages, self.rubric)
        self.rubric['supporting_copy']['page:p'] = {'basis':'同图对照', 'figure_led':'从两条折线读出峰值出现的先后'}
        self.assertEqual(planned(self.pages, self.rubric), {})

    def test_concrete_rewrite_required(self):
        self.row.update(text=[self.first,self.second], outline_copy={'a':'第一笔向下', 'b':self.second})
        self.report['readback']['a'].update(rewritten='待核对')
        self.assertFalse(observed(self.report, self.row))
        self.report['readback']['a'].update(rewritten='补出是哪一横，仍交代收笔方向')
        self.assertTrue(observed(self.report, self.row))

    def test_pending_not_a_reading(self):
        slide = {'id':'graph', 'title':'标题', 'visuals':['figure'], 'reading':[
            {'question':'两线先后顺序如何？', 'answer':'待补', 'evidence':[{'visual':1}]}]}
        with self.assertRaises(ValueError):
            planned_facts(slide)
        with self.assertRaises(ValueError):
            validate_reading_plan({'slides':[slide]})
        item = {'answer':'第一条更早', 'anchor': {'detail':'待核对','region':[0,0,1,1]}}
        self.assertFalse(observed_answer(item, slide['title'], []))

    def test_literal_state_may_be_quoted(self):
        item = {'answer':'第三组的审核状态为待核对', 'anchor':{'quote':'第三组 待核对'}}
        self.assertTrue(observed_answer(item, '审核进度', ['第三组 待核对']))

    def test_task_not_ready(self):
        with self.assertRaisesRegex(ValueError,'question'):
            reader_questions(self.pages, {'reading_map':{'p':['key']}},
                             {'reading_tasks':{'key':{'question':'如何辨认','basis':'待补','pass_if':'看出笔画差别'}}})

    def test_empty_basis_cannot_relax_whole_reference(self):
        use = {'mode':'adapt','scope':'accent','scope_basis':'待补', 'pages':['r1']}
        self.assertEqual(primary_reference({'reference_use':use}), 'r1')
        use['scope_basis'] = '只借左上角一枚飘带'
        self.assertIsNone(primary_reference({'reference_use':use}))


if __name__ == '__main__':
    unittest.main()
