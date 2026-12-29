import unittest
from unittest.mock import patch
from PIL import Image,ImageDraw
import ink_edges as edge


class InkEdgeTests(unittest.TestCase):
    def setUp(self):
        self.left=edge.region('0,.10,.50,.80')
        self.right=edge.region('.50,.10,.50,.80')
        self.c=edge.rgb('781234')
        im=Image.new('RGB',(200,100),'white')
        d=ImageDraw.Draw(im)
        d.rectangle([12,21,78,61],fill=self.c)
        d.rectangle([113,27,176,65],outline=self.c,width=2)
        self.im=im

    def measure(self,image=None,**options):
        return edge.compare(self.im if image is None else image,self.left,self.right,self.c,width=200,**options)

    def test_ink_not_frame(self):
        self.assertEqual(self.measure()['second_minus_first'],{'top':6,'bottom':4})
        scaled=self.im.resize((400,200),Image.Resampling.NEAREST)
        self.assertEqual(self.measure(scaled)['second_minus_first'],self.measure()['second_minus_first'])

    def test_ignores_one_stray_pixel(self):
        self.im.putpixel((61,13),self.c)
        self.assertEqual(self.measure()['first_px']['top'],21)

    def test_cut_or_blank_no_claim(self):
        self.im.putpixel((0,32),self.c)
        self.assertNotIn('second_minus_first',self.measure())
        self.c=edge.rgb('00FFFF')
        self.assertNotIn('second_minus_first',self.measure())
        self.c=edge.rgb('#ffffff')
        self.assertNotIn('second_minus_first',self.measure())

    def test_invalid_samples(self):
        for s in ['0,0,1','0,-1,1,1','0,0,0,0','0,0,nan,0.2','.4,0,.7,.5']:
            with self.assertRaises(ValueError):edge.region(s)
        for s in ['black','zzz','#12','ff329999']:
            with self.assertRaises(ValueError):edge.rgb(s)
        with self.assertRaises(ValueError):self.measure(tolerance=255)
        with self.assertRaises(ValueError):edge.compare(self.im,self.left,self.left,self.c)

    def test_margins_and_slides(self):
        with patch.object(edge,'load_frame',side_effect=[self.im,Image.new('RGB',(240,100))]):
            with self.assertRaises(ValueError):edge.inspect(['before','after'],self.left,self.right,self.c,40,200)


if __name__=='__main__':unittest.main()
