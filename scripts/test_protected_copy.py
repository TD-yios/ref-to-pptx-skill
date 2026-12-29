"""Opt-in wording, channel and page sequence. No renderer or network required."""
from copy import deepcopy
from io import BytesIO
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from production_review import load_originals, plan_coverage
from protected_copy import check_source, contains, record_page_order
from verify_pptx import A, P, verify_required_delivery


class ProtectedPassages(unittest.TestCase):
    def setUp(self):
        self.sentence='铁片弯曲，弹簧没有伸长。'
        self.order=['observation','explanation']
        entry={'role':'required','basis':'Preserve two pages','file':'source.txt','sha256':'unused',
               'items':{},'page_order':self.order}
        self.entry=entry
        self.plan={'brief':{},'content_intake':{'author':'writer','original_inventory':{'file':'input.json'}},
                   'sources':[{'id':'brief','kind':'supplied'}], 'requirements':[],'slides':[]}
        for i,(key,caption) in enumerate(zip(self.order,[self.sentence,'读出变化'])):
            pid=f'result-{i}'
            entry['items'][key]={'text':'instruction','locator':'line '+str(i+1),'where':'screen'}
            self.plan['requirements'].append({'id':key,'source':'brief','origin':'user','scope':'pages',
                'locator':'line '+str(i+1),'delivery':{'where':'screen','page':pid,'quote':caption}})
            self.plan['slides'].append({'id':pid,'requirements':[key]})
        entry['items'][self.order[0]]['verbatim']=self.sentence
        self.data={k:dict(v,source='brief') for k,v in entry['items'].items()}
        record_page_order('brief',entry,self.data)

    def test_missing_intake_explains_the_required_inventory(self):
        for plan in ({'brief':{'input_mode':'user_outline'}},
                     {'sources':[{'kind':'supplied','id':'notes'}]}):
            with self.subTest(plan=plan), self.assertRaisesRegex(ValueError,'content_intake.original_inventory'):
                load_originals(plan,Path('.'))

    def test_inventory_precedes_outline(self):
        plan=deepcopy(self.plan)
        del plan['slides'],plan['requirements']
        record=json.dumps({'reviewer':'reader','sources':{'brief':self.entry}}).encode()
        with patch('production_review.reference_file',side_effect=[Path('input.json'),Path('source.txt')]), \
             patch('production_review.checked_bytes',side_effect=[record,self.sentence.encode()]):
            self.assertEqual(load_originals(plan,Path('.')),self.data)

    def test_protected_and_normal_coexist(self):
        plan_coverage(self.plan,self.data)
        self.plan['requirements'][1]['delivery']['quote']='换个说法'
        plan_coverage(self.plan,self.data)

    def test_source_modified_or_word_lost(self):
        items=self.entry['items']
        check_source(items,Path('raw.md'),('\ufeff'+self.sentence).encode('utf8'))
        with self.assertRaises(ValueError):check_source(items,Path('raw.txt'),b'not in this text')
        for value in [True,[],None,'','  ']:
            items['observation']['verbatim']=value
            with self.assertRaises(ValueError):check_source(items,Path('raw.docx'),b'')

    def test_partial_excerpt_visual_or_notes_cannot_substitute(self):
        route=self.plan['requirements'][0]['delivery']
        for q in [self.sentence[:4],self.sentence.replace('没有',''),self.sentence[:-1]]:
            route['quote']=q
            with self.assertRaises(ValueError):plan_coverage(self.plan,self.data)
        route['quote']=self.sentence
        route['where']='notes'
        with self.assertRaises(ValueError):plan_coverage(self.plan,self.data)
        route.update(where='screen',visual='look closely',region=[.1,.1,.4,.4])
        with self.assertRaises(ValueError):plan_coverage(self.plan,self.data)

    def test_order_only_if_explicit(self):
        self.plan['slides'].reverse()
        with self.assertRaises(ValueError):plan_coverage(self.plan,self.data)
        self.entry.pop('page_order')
        record_page_order('brief',self.entry,self.data)
        plan_coverage(self.plan,self.data)

    def test_same_slide_and_bad_sequence(self):
        self.plan['slides'][0]['requirements'].append('explanation')
        self.plan['requirements'][1]['delivery']['page']='result-0'
        with self.assertRaises(ValueError):plan_coverage(self.plan,self.data)
        for order in [[],None,'first',['observation']*2,['observation','extra']]:
            self.entry['page_order']=order
            with self.assertRaises(ValueError):record_page_order('brief',self.entry,self.data)

    def test_spacing_and_numeric_tokens(self):
        for whole,quote in [('10','1 0'),('100','10'),('notable','not able'),('A-B','A−B'),('a b','ab'),('错','錯')]:
            self.assertFalse(contains(whole,quote))
        self.assertTrue(contains('not\nable','not able'))
        self.assertTrue(contains('弹簧没\n有伸长','弹簧没有伸长'))
        self.assertTrue(contains('a\u0301','á'))

    def read_package(self,screen,notes='',channel='screen'):
        # A run split by a type change may occur even inside a single word.
        def para(t):
            return '<a:p>'+''.join('<a:r><a:t>'+k+'</a:t></a:r>' for k in (t[:2],t[2:]))+'</a:p>'
        fake=BytesIO()
        with ZipFile(fake,'w') as z:
            z.writestr('ppt/slides/slide1.xml',f'<p:sld xmlns:p="{P}" xmlns:a="{A}">{para(screen)}</p:sld>')
            z.writestr('ppt/slides/_rels/slide1.xml.rels','<Relationships><Relationship Type="example/notesSlide" Target="../notesSlides/notesSlide1.xml"/></Relationships>')
            z.writestr('ppt/notesSlides/notesSlide1.xml',f'<p:notes xmlns:a="{A}" xmlns:p="{P}"><p:sp><p:nvSpPr><p:nvPr><p:ph type="body"/></p:nvPr></p:nvSpPr><p:txBody>{para(notes)}</p:txBody></p:sp></p:notes>')
        report={'pages':[{'page':1,'part':'ppt/slides/slide1.xml','text':self.sentence}]}
        req=deepcopy(self.plan['requirements'][0])
        req['delivery']['where']=channel
        return verify_required_delivery({'requirements':[req]},['result-0'],report,fake,self.data)

    def test_actual_screen_over_assembled_report(self):
        self.assertEqual(self.read_package(self.sentence)[0]['check'],'matched protected passage')
        with self.assertRaises(ValueError):self.read_package(self.sentence[:4],self.sentence)
        with self.assertRaises(ValueError):self.read_package(self.sentence.replace('没有',''))

    def test_notes_and_reference_only(self):
        self.assertEqual(self.read_package('',self.sentence,'notes')[0]['check'],'matched protected passage')
        with self.assertRaises(ValueError):self.read_package(self.sentence,'','notes')
        with self.assertRaises(ValueError):self.read_package('','先介绍。\n参考资料\n'+self.sentence,'notes')


if __name__=='__main__':unittest.main()
