import unittest
from information_density import fact_key, recorded_fact, review_plan, observed_facts, thresholds
from production_review import effective_prose
from production_policy import without_list_label
from reading_review import observed_answer


class CountedFacts(unittest.TestCase):
    def test_markers_only(self):
        value='卸载后第二段曲线仍有明显残余'
        for lead in ('1、','三、','1. ','要点 3：','事实一：','Fact 2: ','• ','- ','* '):
            self.assertEqual(fact_key(lead+value),fact_key(value))
        self.assertFalse(recorded_fact('要点 4：待定'))
        self.assertFalse(recorded_fact('Fact 2: TBD'))
        self.assertFalse(recorded_fact('1、——'))
        self.assertTrue(recorded_fact('登记表中状态写着“待定”'))

    def test_numbered_conditions_are_real(self):
        for item in ['1、2 号门','二、三两组','1.3 秒','-  3.5 秒','+ .5 mm','试验 2：降低','图3：曲线重合','12 MPa','第 3 次']:
            self.assertEqual(item,without_list_label(item))
        groups=['第1组 1.2 mm','第2组 1.2 mm','第1组 12 mm','第2组 −1.2 mm']
        self.assertEqual(4,len({fact_key(t) for t in groups}))

    def test_no_credit_for_renumbered_plans_or_readbacks(self):
        values=[f'要点 {k}：高温下更早断裂' for k in range(1,5)]
        def plan(s):return dict(answer=s,evidence=[dict(visual=1)])
        def read(s):return dict(answer=s,anchor=dict(region=[.1,.1,.7,.4],detail=s))
        data=dict(id='page',title='试验',reading=[dict(details=[plan(s) for s in values])],visuals=['图'])
        with self.assertRaises(ValueError):
            review_plan({'slides':[data]},{'1':data},{'information_credit':{'page':[1,2,3,4]}},{})
        self.assertFalse(observed_facts({'facts':[read(s) for s in values]},
                                       {'minimum_facts':4,'title':'试验','text':[]},observed_answer))

    def test_reference_minimum_does_not_grow_with_list_labels(self):
        page={'id':'slide','reference_use':{'mode':'direct','pages':['ref']}}
        rubric={'information_references':{'ref':{'route':'Compare the two curves','entry':'The first point',
                'facts':['1. Both start at zero','2. Both start at zero']}}}
        with self.assertRaises(ValueError):thresholds({}, {'1':page},rubric,{})

    def test_transcript_numbering_and_source(self):
        text='受力后材料出现位移'
        lines='\n'.join(f'{i}、{text}。' for i in range(1,7))
        self.assertEqual(effective_prose(lines,'han'),len(text))
        self.assertEqual(effective_prose(lines,'han',originals=[text]),0)
        self.assertEqual(effective_prose('Fact 1: The object moves.\nPoint 2: The object moves.','words'),3)

    def test_distinct_measures_and_limits(self):
        for pair in [('1.2','12'),('−1','1'),('-   2','2'),('3%','3'),('≤20','≥20'),('1:20','120')]:
            article='\n'.join('偏差为'+s+'毫米。'for s in pair)
            self.assertEqual(effective_prose(article,'han'),10,pair)


if __name__=='__main__':unittest.main()
