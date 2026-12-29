"""Exercise explicit grouping on a tiny, deterministic native slide."""
import copy
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET
from edit_groups import MARKER, Q, a, p, expose_children, requests, separate


def wrapped(name, number):
    g=ET.Element(p+'grpSp')
    meta=ET.SubElement(g,p+'nvGrpSpPr')
    ET.SubElement(meta,p+'cNvPr',name=name,id=str(number))
    ET.SubElement(meta,p+'cNvGrpSpPr')
    ET.SubElement(meta,p+'nvPr')
    xf=ET.SubElement(ET.SubElement(g,p+'grpSpPr'),a+'xfrm')
    for k in ('off','ext','chOff','chExt'):
        ET.SubElement(xf,a+k,{'x':'12','y':'190'} if k.lower().endswith('off') else {'cx':'200','cy':'60'})
    for j,kind in enumerate(['grpSp','pic'],1):
        leaf=ET.SubElement(g,p+kind)
        owner=ET.SubElement(leaf,p+('nvGrpSpPr' if j==1 else 'nvPicPr'))
        ET.SubElement(owner,p+'cNvPr',name=name+'-'+str(j),id=str(number+j))
    return g


class ExplicitGroupTests(unittest.TestCase):
    def setUp(self):
        self.slide=ET.Element(p+'sld')
        self.tree=ET.SubElement(ET.SubElement(self.slide,p+'cSld'),p+'spTree')
        for i,key in enumerate(['before','first','between','second','after']):
            self.tree.append(wrapped(key,10*i+1))
        self.group=self.tree[1]
        self.svg=ET.Element(Q+'svg')
        self.marked=ET.SubElement(self.svg,Q+'g',{'id':'main',MARKER:'true'})
        for kind in ('g','g'):
            ET.SubElement(self.marked,Q+kind)

    def unchanged(self,names=('first',)):
        old=ET.tostring(self.slide)
        with self.assertRaises(ValueError):separate(self.slide,names)
        self.assertEqual(ET.tostring(self.slide),old)

    def test_unmarked_does_not_access_package(self):
        del self.marked.attrib[MARKER]
        self.assertEqual(requests(self.svg),[])
        expose_children(Path('not-an-export'),{})

    def test_ambiguous_and_nested(self):
        self.assertEqual(requests(self.svg),['main'])
        self.marked[0].set('id','main')
        with self.assertRaises(ValueError):requests(self.svg)
        wrapper=ET.Element(Q+'svg')
        wrapper.append(self.svg)
        self.marked[0].set('id','other')
        with self.assertRaises(ValueError):requests(wrapper)

    def test_empty_single_or_named_wrapper(self):
        for attr,val in [(MARKER,'false'),('data-pptx-shape-name','custom'),('id',' ')]:
            svg=copy.deepcopy(self.svg)
            svg[0].set(attr,val)
            with self.assertRaises(ValueError):requests(svg)
        self.marked.remove(self.marked[0])
        with self.assertRaises(ValueError):requests(self.svg)

    def test_two_opt_ins_preserve_identity_order(self):
        expected=[self.tree[0],*self.tree[1][2:],self.tree[2],*self.tree[3][2:],self.tree[4]]
        old=[ET.tostring(n) for n in expected]
        separate(self.slide,['second','first'])
        self.assertEqual(list(self.tree),expected)
        self.assertEqual([ET.tostring(n) for n in self.tree],old)

    def test_no_partial_release(self):
        self.unchanged(['first','first'])
        self.unchanged(['first','absent'])
        self.unchanged(['first-1'])
        self.tree[3][0][0].set('name','first')
        self.unchanged()

    def test_nonidentity_protected(self):
        xf=self.group[1][0]
        for node,attr,value in [(xf,'rot','60000'),(xf,'flipH','1'),(xf[0],'x','1'),(xf[2],'y','99'),(xf[3],'cx','5')]:
            previous=dict(node.attrib)
            node.set(attr,value)
            self.unchanged()
            node.attrib=previous
        for el in (xf[1],xf[3]):el.set('cx','0')
        self.unchanged()

    def test_attached_effects_clicks_and_metadata(self):
        for parent,sub in [(self.group[1],a+'effectLst'),(self.group[0][0],a+'hlinkClick'),(self.group[0][2],p+'ph')]:
            item=ET.SubElement(parent,sub)
            self.unchanged()
            parent.remove(item)
        self.group[0][0].set('descr','do not lose me')
        self.unchanged()

    def test_references_and_duplicate_ids(self):
        for q in [a+'stCxn',a+'endCxn',p+'spTgt']:
            node=ET.SubElement(self.tree[0],q)
            node.set('spid' if q==p+'spTgt' else 'id','11')
            self.unchanged()
            self.tree[0].remove(node)
        self.tree[-1][0][0].set('id','11')
        self.unchanged()

    def test_timed_or_extended_slides(self):
        for k in ['timing','transition','extLst']:
            el=ET.SubElement(self.slide,p+k)
            self.unchanged()
            self.slide.remove(el)


if __name__=='__main__':unittest.main()
