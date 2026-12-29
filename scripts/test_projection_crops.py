"""Local previews must be small, reproducible and tied to the right render."""
from pathlib import Path
import tempfile
import unittest
from PIL import Image
import projection_diff as diffs


class FocusedInspection(unittest.TestCase):
    def setUp(self):
        self.a=Image.new('RGB',(1600,900),'white')
        self.b=self.a.copy()
        self.b.paste('#274e42',(4,4,165,44))
        self.result=diffs.compare(self.a,self.b,bounds={'caption':dict(x=2,y=2,w=170,h=44)})

    def test_corners_keep_real_context(self):
        for xy in ([0,0,.01,.05],[.95,.89,.05,.11],[.42,.42,.12,.16]):
            with self.subTest(xy=xy):
                x,y,w,h=xy
                l,t,r,b=diffs.context_box(xy)
                self.assertTrue(0<=l<=x<x+w<=r<=1 and 0<=t<=y<y+h<=b<=1)
                self.assertTrue(r-l>=.20 and b-t>=.2)

    def test_upright_crop_order_and_size(self):
        a=Image.new('RGB',(3000,1600),'#314590')
        b=Image.new('RGB',(1500,800),'#ede1c8')
        view=diffs.preview_crop(a,b,[.1,.1,.6,.75])
        self.assertLessEqual(view.width,976)
        self.assertLessEqual(view.height,340)
        self.assertEqual(view.getpixel((6,6)),(49,69,144))
        self.assertEqual(view.getpixel((view.width-6,6)),(237,225,200))

    def test_advisory_only_and_deduplicated(self):
        with tempfile.TemporaryDirectory() as name:
            d=Path(name)
            none=diffs.save_crops(d,1,self.a,self.a,diffs.compare(self.a,self.a))
            self.assertEqual(none,[])
            first=diffs.save_crops(d,1,self.a,self.b,self.result)
            self.assertEqual(first,diffs.save_crops(d,1,self.a,self.b,self.result))
            self.assertTrue(0<len(first)<=3)
            self.assertEqual(len(list(d.iterdir())),len(first))
            self.assertNotIn('passed',self.result)
            # A damaged local copy must never silently stand in for a new crop.
            Path(first[0]).write_bytes(b'incomplete local copy')
            with self.assertRaises(ValueError):
                diffs.save_crops(d,1,self.a,self.b,self.result)

    def test_bad_areas_rejected(self):
        for r in ([-.1,.1,.1,.1],[0,0,0,0],[.9,.4,.9,.3],[0,0,float('nan'),1]):
            with self.subTest(r=r):
                with self.assertRaises(ValueError):diffs.context_box(r)


if __name__=='__main__':
    unittest.main()
