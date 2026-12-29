"""Acceptance cases for layout, scope, evidence and review. All examples are synthetic."""
import unittest
from unittest.mock import patch

import content_gate as gate
import information_density as density
from production_policy import independent_reviewer, validate_production, FIELDS
from reading_review import information_pages, supports_values
from reference_fidelity import validate_relation
import supporting_copy


def poster():
    group = dict(id='lead', role='标题', font='宋体', font_reason='瘦长竖画接近树干',
                 setting='字靠下排，留出斜光', anchor='贴齐树影下沿', basis='同原稿视线落点',
                 copy=[1], region=[.1,.5,.4,.1])
    layout = dict(text=[group], visuals=[], background='暖灰底', layers='人影压住字角',
                  basis='沿树影看向标题', failure='看不清题中的第二字')
    return {'id':'opening', 'content':['入林'], 'visuals':[], 'design':{'poster_layout':layout}}


def check_creative(slide):
    # Isolate the content-basis branch from the independent reviewer I/O.
    slide=dict(slide,content=['城区回环减少误差'],visuals=[])
    row=dict(issues=[],audience_test='比较误差',layout_trace='沿横轴看差值',
             observed_result='找到两处拐点',roles={'claim':[1]})
    intake = {'schema':1,'review_protocol':'independent-v1','basis':{'kind':'creative'},
              'plan_review':{},'pages':{slide['id']:row}}
    plan = {'brief':{'input_mode':'broad_brief'}, 'slides':[slide], 'content_intake':intake}
    intake['draft_sha256'] = gate.fingerprint(plan)
    with patch.object(gate,'accepted_review'), patch.object(gate,'require_source_coverage'), \
            patch.object(gate,'validate_reading_plan'), patch.object(gate,'photo_review_rows',return_value={}), \
            patch.object(gate,'reference_ids',return_value=set()):
        gate.require(plan,for_new_build=True)


class ActualScope(unittest.TestCase):
    def test_information_cannot_hide_behind_a_display_label(self):
        with self.assertRaisesRegex(ValueError,'result'):
            information_pages({'slides':[dict(id='result',reading_role='poster',page_style={'family':'information'})]})

    def test_custom_cover_stays_display(self):
        plan={'content_intake':{'information_families':['book']},
              'slides':[dict(id='title',page_style={'family':'book'},reading_role='cover')]}
        self.assertEqual(information_pages(plan),{})

    def test_explanation_in_a_poster_can_be_an_information_page(self):
        slide=dict(id='method',reading_role='information',design={'density':{'mode':'poster'}})
        self.assertEqual(information_pages({'slides':[slide]}),{'1':slide})

    def test_new_explicit_information_needs_a_factual_basis_without_family_list(self):
        with self.assertRaisesRegex(ValueError, 'researched or supplied'):
            check_creative({'id':'data','reading_role':'information','sources':[]})

    def test_accent_does_not_import_the_unrelated_fact_count(self):
        slide={'id':'margin','reference_use':{'mode':'adapt','pages':['map'],'scope':'accent',
                                           'scope_basis':'Only the thin line beside the title.'}}
        rubric={'information_references':{'map':{'facts':['area','depth','roads','distance','year','altitude'],
                                                 'entry':'top map','route':'from the map to its legend'}}}
        self.assertEqual(density.thresholds({}, {'1':slide},rubric,{}),{'margin':4})
        slide['reference_use'].pop('scope')
        self.assertEqual(density.thresholds({}, {'1':slide},rubric,{}),{'margin':6})


class ReviewDiscipline(unittest.TestCase):
    def test_review_name_normalization(self):
        for a in ['Editor\u200b', 'Ｅｄｉｔｏｒ', '\u200b', 'EDI\u2060TOR']:
            with self.subTest(reviewer=a): self.assertFalse(independent_reviewer(a,'Editor'))
        self.assertTrue(independent_reviewer('Editor 2','Editor'))

    def test_no_copying_the_observation_into_its_failure_test(self):
        record={'region':[.2,.3,.2,.15],'observation':'雾层渐隐','failure':' 雾层渐隐。','challenge':None}
        with self.assertRaisesRegex(ValueError, 'failure'):
            validate_relation(record,'edge')
        validate_relation(dict(record,failure='林子顶端出现一整条硬边'),'edge')

    def test_finish_dimensions_cannot_all_have_the_same_boilerplate(self):
        plan={'brief':{'production':{'mode':'standard','basis':'展览导览','review_protocol':'per-page-v1'}},
              'slides':[{'id':'compare','design':{'finish_plan':dict.fromkeys(FIELDS,'保持画面平衡。')}}]}
        with self.assertRaisesRegex(ValueError,'compare'):
            validate_production(plan)
        plan['slides'][0]['design']['finish_plan']=dict(zip(FIELDS,['右上三条曲线','能找到拐点','共享横轴','下一页沿用尺度']))
        self.assertTrue(validate_production(plan))

    def test_repeat_in_one_paragraph_does_not_buy_poster_depth(self):
        slide=poster()
        slide['design']['poster_layout']['background']='背景有层次，注意主体清晰。'*70
        with self.assertRaisesRegex(ValueError,'distinct'):
            gate.require_poster_layout(slide)

    def test_substantive_unique_description_remains_valid(self):
        slide=poster()
        slide['design']['poster_layout']['layers']=''.join(
            f'图{i}的下方标注从原图第{i}条路线开始读，避开右侧对应线段的交点。' for i in range(24))
        gate.require_poster_layout(slide)

    def test_explicit_unfinished_readback_is_not_a_pass(self):
        row={'jobs':{'承接':'解释红线的拐点'},'title':'流量','text':['拐点出现在入口关闭后']}
        note={'status':'passed','hierarchy':'小标题下有单行解释','comparison':'图上的竖线与开关事件对齐',
              'readback':{'承接':{'where':'红线右下角','quote':'入口关闭后','adds':'待补'}}}
        self.assertFalse(supporting_copy.observed(note,row))
        note['readback']['承接']['adds']='关闭先于曲线的变化'
        self.assertTrue(supporting_copy.observed(note,row))
        self.assertTrue(supporting_copy.observed({'status':'failed'},row))


class NumericEvidence(unittest.TestCase):
    def test_numbers_keep_sign_and_unit(self):
        for answer,source in [('变化 +3.2%', '变化 −3.2%'),('3%', '共3组'),('5%', '5‰'),
                              ('误差12.5%', '误差12.5个百分点'),('变化为 -4', '增加4')]:
            with self.subTest(a=answer,b=source):
                self.assertFalse(supports_values(answer,source,None))

    def test_number_in_a_word_or_unsupported_calculation(self):
        self.assertFalse(supports_values('增加999件','只做了一次','已核对'))
        self.assertFalse(supports_values('增加999件','原来有 5 件','已核对'))
        self.assertFalse(supports_values('结果 42ms','结果 14ms',None))

    def test_no_extra_work_for_an_actual_match(self):
        for a,b in [('变化−2.5%','变化 -2.50％'), ('23%','总比例为２３ %'), ('1,240','1240人'),
                    ('2 ms','用时2ms'), ('4','区间3–4'), ('−2','变化 -2'), ('3','+3')]:
            with self.subTest(a=a,b=b):
                self.assertTrue(supports_values(a,b,None))

    def test_computed_facts_units_and_nonnumeric_visual_evidence(self):
        for a,b,w in [('74%','37/50','37 divided by 50 is 74%.'),
                      ('1000 ms','1 s','1 s × 1000 = 1000 ms'),
                      ('早于对照组','红线峰值在蓝线左边',None),
                      ('4个阶段','四段','四对应4')]:
            with self.subTest(a=a,b=b):
                self.assertTrue(supports_values(a,b,w))


class OutlineExample(unittest.TestCase):
    def test_documented_plan_needs_no_unpublished_source_files(self):
        import json
        from pathlib import Path
        from authoring_gate import outline_inputs
        from plan_project import documents
        example = Path(__file__).resolve().parents[1] / 'references' / 'plan.example.json'
        plan = json.loads(example.read_text(encoding='utf-8-sig'))
        outline_inputs(plan, example.parent, example.parent / 'review-history')
        outline, _ = documents(plan)
        for page in plan['slides']:
            self.assertIn(page['title'], outline)


if __name__=='__main__':
    unittest.main()
