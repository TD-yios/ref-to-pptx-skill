"""Exercise both fresh initialization and archived projects with local in-memory fixtures."""
import hashlib
from pathlib import Path
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET
from raster_roles import check_roles,prepare,role_map


def sha(name):
    return hashlib.sha256((name+'.png').encode()).hexdigest()


def document(explicit=True,prefix='',names=('first','second'),files=('first','second')):
    items=[]
    for name,file,key in zip(names,files,('first','second')):
        attr=f' data-ref-asset="{key}"' if explicit else ''
        items.append(f'<image id="{prefix}{name}" href="{file}.png"{attr}/>')
    return ET.fromstring('<svg xmlns="http://www.w3.org/2000/svg">'+''.join(items)+'</svg>')


class RasterRoles(unittest.TestCase):
    def setUp(self):
        self.slide={'id':'test','visuals':[{'kind':'raster','asset':key} for key in ('first','second')]}
        self.byid={key:{'id':key,'sha256':sha(key)} for key in ('first','second')}
        self.root=Path('unit')/'project'/'svg_output'
        files=patch.object(Path,'is_file',return_value=True)
        data=patch.object(Path,'read_bytes',new=lambda p:p.name.encode())
        for m in (files,data):
            m.start()
            self.addCleanup(m.stop)

    def test_complete_id_match_rejects_swapped_sources(self):
        good=document(False,'p1-')
        self.assertEqual(2,len(check_roles(self.slide,good,self.byid,self.root,prefix='p1-')))
        swapped=document(False,'p1-',files=('second','first'))
        with self.assertRaisesRegex(ValueError,'differs from planned asset first'):
            check_roles(self.slide,swapped,self.byid,self.root,prefix='p1-')

    def test_unrelated_old_slots_must_not_be_guessed(self):
        for names in (('hero','hero2'),('first','hero2'),('first','first')):
            self.assertEqual({},role_map(self.slide,document(False,names=names)))

    def test_declared_bindings_survive_order_change(self):
        images=document(names=('hero','inset'))
        record=check_roles(self.slide,images,self.byid,self.root)
        images[:]=reversed(list(images))
        self.assertEqual(record,check_roles(self.slide,images,self.byid,self.root,frozen=record))
        del images[1].attrib['data-ref-asset']
        with self.assertRaisesRegex(ValueError,'registered picture role'):
            check_roles(self.slide,images,self.byid,self.root,frozen=record)

    def test_only_explicit_roles_complete_missing_hash_before_materialization(self):
        del self.byid['second']['sha256']
        plan={'slides':[self.slide],'assets':list(self.byid.values())}
        def initialize(explicit):
            return prepare(plan,[({},'test',self.root/'one.svg',document(explicit))])
        with self.assertRaisesRegex(ValueError,'data-ref-asset'):
            initialize(False)
        self.assertEqual('second',initialize(True)['test']['second'])
        self.assertEqual(sha('second'),self.byid['second']['sha256'])
        self.byid['second']['sha256']='f'*64
        with self.assertRaisesRegex(ValueError,'differs'):
            initialize(True)
        self.assertEqual('f'*64,self.byid['second']['sha256'])

    def test_unknown_duplicate_missing_and_conflicting_role(self):
        for name in ('','first'):
            with self.assertRaisesRegex(ValueError,'unique'):
                role_map(self.slide,document(names=('first',name)))
        svg=document()
        svg[0].set('data-ref-asset','unplanned')
        with self.assertRaisesRegex(ValueError,'planned visual'):
            role_map(self.slide,svg)
        svg[0].set('data-ref-asset','second')
        with self.assertRaisesRegex(ValueError,'differs'):
            check_roles(self.slide,svg,self.byid,self.root)

    def test_no_remote_or_outside_compiled_source(self):
        for src in ('https://example.invalid/a.png','../../../a.png'):
            svg=document()
            svg[0].set('href',src)
            with self.assertRaises(ValueError):
                check_roles(self.slide,svg,self.byid,self.root)
if __name__=='__main__':
    unittest.main()
