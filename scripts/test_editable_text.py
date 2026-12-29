"""Synthetic SVG and slide XML only. No input presentations required."""
import unittest
from io import BytesIO
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile
from editable_text import A, P, blocks, prepare_new_slide, verify_slide
from verify_pptx import verify_authored_content

ROWS = ['连续试验里有几段记录', '偏差超过预期。其中有一段', '始终落在屏幕的右侧。']
COPY = ''.join(ROWS)
END = '再查第一次出现时的位置。'
BODY = ('<text id="body" x="40" y="80" data-ref-flow="wrap">'+ROWS[0]+
        ''.join(f'<tspan x="40" dy="32">{s}</tspan>' for s in ROWS[1:])+'</text>')
NOTE = f'<text id="note" x="40" y="181" font-weight="700" fill="#04518a" data-ref-flow="label">{END}</text>'


def source(inner):
    return ET.fromstring('<svg xmlns="http://www.w3.org/2000/svg"><g font-size="21">'+inner+'</g></svg>')


def stack(rows, space=32, extra=''):
    return ''.join(f'<text id="r{i}" x="40" y="{80+i*space}" {extra}>{s}</text>'
                   for i,s in enumerate(rows))


def shape(name, rows):
    body = '<a:br/>'.join(f'<a:r><a:rPr b="1"/><a:t>{t}</a:t></a:r>' for t in rows)
    return (f'<p:sp><p:nvSpPr><p:cNvPr name="{name}"/></p:nvSpPr>'
            f'<p:txBody><a:bodyPr wrap="none"><a:spAutoFit/></a:bodyPr>'
            f'<a:p>{body}</a:p></p:txBody></p:sp>')


def slide(*contents):
    return ET.fromstring(f'<p:sld xmlns:p="{P[1:-1]}" xmlns:a="{A[1:-1]}"><p:grpSp>'
                         + ''.join(contents)+'</p:grpSp></p:sld>')


class EditBlocks(unittest.TestCase):
    def test_split_prose_rejected_without_plan(self):
        with self.assertRaisesRegex(ValueError,'paragraph split'):
            blocks(source(stack(ROWS)+NOTE), 1)

    def test_split_short_lines_with_copy(self):
        with self.assertRaisesRegex(ValueError,'paragraph split'):
            blocks(source(stack(['日照结束', '路灯亮起'])), 1, ['日照结束路灯亮起'])

    def test_absolute_line_coordinates_cannot_silently_fall_back_to_split(self):
        for change in ['y="112"','x="52" dy="32"', 'dx="4" dy="32"']:
            with self.subTest(change=change),self.assertRaisesRegex(ValueError,'positioned'):
                blocks(source(BODY.replace('x="40" dy="32"',change)), 3)

    def test_same_style_is_not_a_reason_to_join(self):
        cases = [stack(['甲组第一张图。','乙组第二张图。']),stack(ROWS,space=90),
                 stack(['• '+x for x in ROWS]),stack(ROWS,extra='data-ref-flow="label"'),
                 stack(ROWS[:2]).replace('x="40" y="112"','x="420" y="112"')]
        for sample in cases:
            with self.subTest(sample=sample):
                blocks(source(sample), 1)

    def test_body_and_conclusion_are_separate(self):
        bad = BODY.replace('</text>',f'<tspan x="40" dy="32" fill="blue">{END}</tspan></text>')
        with self.assertRaisesRegex(ValueError,'separately planned'):
            blocks(source(bad), 1, [COPY, END])
        expected = blocks(source(BODY+NOTE), 1, [COPY, END])
        self.assertEqual([b.name for b in expected], ['body','note'])

    def test_inline_emphasis_is_not_a_new_box(self):
        rich = BODY.replace('连续试验', '<tspan fill="red">连续</tspan><tspan>试验</tspan>')
        frames = blocks(source(rich+NOTE), 2)
        self.assertEqual([b.lines for b in frames],[3,1])
        self.assertEqual(frames[0].value,COPY)

    def test_only_prose_reflows_in_a_mixed_slide(self):
        title = BODY.replace('id="body"', 'id="title"').replace('"wrap"', '"fixed"')
        expected = blocks(source(BODY+NOTE+title),1,[COPY,END])
        rendered = slide(shape('body',ROWS),shape('note',[END]),shape('title',ROWS))
        before = [ET.tostring(el) for el in list(rendered.iter(P+'sp'))[1:]]
        prepare_new_slide(rendered, expected, 1)
        self.assertEqual(verify_slide(rendered, expected, 1), dict(page=1,frames=3,reflow=1))
        first,second,third = list(rendered.iter(P+'sp'))
        self.assertEqual([ET.tostring(second),ET.tostring(third)],before)
        self.assertEqual(len(list(first.iter(A+'br'))),0)
        self.assertEqual(len(list(first.iter(A+'rPr'))),1)
        self.assertEqual(first.find('.//'+A+'rPr').get('b'),'1')
        self.assertEqual(''.join(t.text for t in first.iter(A+'t')),COPY)
        self.assertEqual(len(list(third.iter(A+'br'))),2)

    def test_real_style_changes_survive_unwrapping(self):
        expected = blocks(source(BODY), 1)
        tree = slide(shape('body',ROWS))
        list(tree.iter(A+'rPr'))[1].set('b','0')
        prepare_new_slide(tree, expected, 1)
        self.assertEqual([t.get('b') for t in tree.iter(A+'rPr')],['1','0','1'])
        self.assertEqual(''.join(t.text for t in tree.iter(A+'t')),COPY)

    def test_short_prose_can_still_wrap_after_typing(self):
        expected = blocks(source('<text id="b" data-ref-flow="wrap">一行说明</text>'+NOTE), 1)
        tree = slide(shape('b',['一行说明']),shape('note',[END]))
        prepare_new_slide(tree,expected,1)
        self.assertEqual([f.get('wrap') for f in tree.iter(A+'bodyPr')],['square','none'])
        self.assertEqual(verify_slide(tree,expected,1)['reflow'],1)

    def test_original_word_boundaries_remain(self):
        for original,rows in [('Open question',['Open','question']),('2026年',['20','26年']),
                              ('PPTX',['PP','TX']),('第 3 组',['第 3','组'])]:
            with self.subTest(original=original):
                doc = BODY.replace(ROWS[0],rows[0]).replace(ROWS[1],rows[1])
                doc = doc.replace(f'<tspan x="40" dy="32">{ROWS[2]}</tspan>','')
                expected = blocks(source(doc),1,[original])
                tree = slide(shape('body',rows))
                prepare_new_slide(tree,expected,1)
                self.assertEqual(''.join(t.text for t in tree.iter(A+'t')),original)

    def test_unplanned_bilingual_line_preserves_authored_space(self):
        for left,right,gap in [('请打开','Studio',' '),('第','3 组',' '),
                               ('纸张','尺寸',''),('纸张','尺寸','\n  ')]:
            with self.subTest(left=left, gap=gap):
                markup = (f'<text id="line" x="24" y="72" data-ref-flow="wrap">{left}{gap}'
                          f'<tspan x="24" dy="32">{right}</tspan></text>')
                expected = blocks(source(markup), 1)
                tree = slide(shape('line', [left, right]))
                prepare_new_slide(tree,expected,1)
                actual = ''.join(t.text for t in tree.iter(A+'t'))
                self.assertEqual(actual, left+(' ' if gap==' ' else '')+right)
                self.assertEqual(verify_slide(tree, expected, 1)['reflow'],1)

    def test_duplicate_and_missing_shape_identity(self):
        expected = blocks(source(BODY+NOTE),1)
        for xml in [slide(shape('body',ROWS),shape('body',ROWS)),slide(shape('body',[COPY+END]))]:
            with self.assertRaisesRegex(ValueError,'ONE native'):
                verify_slide(xml, expected,1)

    def test_original_still_in_group_but_split_is_not_editable_as_one(self):
        expected = blocks(source(BODY.replace(' data-ref-flow="wrap"','')+NOTE),1)
        bad = slide(*(shape(k,[s])for k,s in zip(['body','body-line-2','body-line-3'],ROWS)),shape('note',[END]))
        with self.assertRaisesRegex(ValueError,'ONE native'):
            verify_slide(bad,expected,1)

    def test_chart_labels_and_definitions_ignored(self):
        self.assertEqual(blocks(source('<g data-pptx-native="table">'+stack(ROWS)+'</g>'
                                       '<defs>'+BODY+'</defs>'),1),[])

    def test_report_checks_native_boundaries_even_when_text_matches(self):
        def run(tree):
            stream = BytesIO()
            with ZipFile(stream,'w') as out:
                out.writestr('slide.xml',ET.tostring(tree))
            report = {'pages':[{'page':1,'part':'slide.xml','text':COPY+END}],'notes':0}
            with patch('verify_pptx.E.parse',return_value=ET.ElementTree(source(BODY+NOTE))):
                verify_authored_content(Path('in-memory-test'),
                    {'pages':[{'page':1,'svg':'input.svg'}]}, report,pptx=stream)
            return report
        with self.assertRaisesRegex(ValueError,'ONE native'):
            run(slide(shape('body',[ROWS[0]]),shape('body2',ROWS[1:]),shape('note',[END])))
        good = slide(shape('body',ROWS),shape('note',[END]))
        with self.assertRaisesRegex(ValueError,'automatic wrap'):
            run(good)
        prepare_new_slide(good,blocks(source(BODY+NOTE),1),1)
        self.assertEqual(run(good)['editable_text'],[dict(page=1,frames=2,reflow=1)])
