import unittest
from PIL import Image
from projection_diff import replacement_delta


class ReplacementDeltaTest(unittest.TestCase):
    def setUp(self):
        self.before=Image.new('RGB',(160,90),'white')
        self.after=self.before.copy()
        self.boxes=[(10,20,50,12),(65,20,50,12)]

    def get(self):
        return replacement_delta(self.before,self.after,self.boxes)

    def test_inclusive_first_exclusive_last(self):
        for xy in [(10,20),(59,31),(65,31),(114,20)]:
            self.after.putpixel(xy,(20,20,20))
        self.assertEqual(self.get()['outside_pixels'],0)
        self.after.putpixel((60,31),(20,20,20))
        self.assertEqual(self.get()['outside_bbox_ltrb_px'],(60,31,61,32))
        self.assertEqual(self.get()['outside_pixels'],1)

    def test_single_channel_weak_noise_and_no_change(self):
        self.assertEqual(self.get()['changed_pixels'],0)
        self.after.putpixel((61,24),(223,255,255))
        self.after.putpixel((62,24),(222,255,255))
        self.assertEqual(self.get()['changed_pixels'],1)
        self.assertEqual(self.get()['outside_pixels'],1)

    def test_slide_edge_can_coincide_with_intended_box(self):
        self.boxes=[(0,0,160,90)]
        self.after.putpixel((159,89),(0,0,0))
        self.assertEqual(self.get()['reaches_slide_edges'],['right','bottom'])
        self.assertEqual(self.get()['outside_pixels'],0)

    def test_invalid_region_or_missing_pixels(self):
        for boxes in ([],[(0,0,0,20)],[(10,True,10,10)],[(1,2)],[(12,2,200,5)],[(-1,2,30,1)]):
            with self.assertRaises(ValueError):replacement_delta(self.before,self.after,boxes)
        with self.assertRaises(ValueError):replacement_delta(self.before,self.after.resize((320,180)),self.boxes)


if __name__=='__main__':unittest.main()
