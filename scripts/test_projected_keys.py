"""No application or user data required."""
import unittest
from PIL import Image, ImageDraw
from projection_diff import compare
from projected_keys import candidates, line_changes


def frames(color='#171717', paper='white', vertical=False):
    a = Image.new('RGB',(1280,720),paper)
    b = a.copy()
    def draw(im,left,right):
        bounds = (59+left,379,59+right,380)
        if vertical:
            x,y,r,b = bounds
            bounds = (y,x,b,r)
        ImageDraw.Draw(im).rectangle(bounds,fill=color)
    for i in range(0,29,6):
        draw(a,i,i+1)
    draw(b,0,28)
    return a,b


def svg(color='#171717', vertical=False, extra='', tag='line'):
    xy = 'x1="380" x2="380" y1="88" y2="59"' if vertical else 'x1="59" x2="88" y1="380" y2="380"'
    if tag=='rect':
        xy='x="55" width="37" y="380" height="64"'
    return (f'<svg viewBox="0 0 1280 720"><g {extra}><{tag} {xy} '
            f'stroke="{color}" stroke-width="2" stroke-dasharray="2,4" /></g></svg>').encode()


class CompareStrokes(unittest.TestCase):
    def test_small_loss_despite_low_page_delta(self):
        a,b = frames()
        self.assertFalse(compare(a,b)['inspect'])
        result = compare(a,b,svg=svg())
        self.assertTrue(result['inspect'])
        self.assertEqual('broken',result['line_changes'][0]['before'])
        self.assertEqual('continuous',result['line_changes'][0]['after'])
        self.assertNotIn('status',result)
        self.assertEqual('broken',line_changes(b,a,svg())[0]['after'])

    def test_cross_size_and_missing_mark(self):
        a,b = frames()
        self.assertFalse(line_changes(a,a.resize((1600,900)),svg()))
        self.assertTrue(line_changes(a,b.resize((1600,900)),svg()))
        self.assertEqual('not located',line_changes(a,Image.new('RGB',a.size,'white'),svg())[0]['after'])

    def test_light_reverse_vertical_line_and_frame(self):
        v,w = frames('#FFFFFF','#162537',True)
        self.assertTrue(line_changes(v,w,svg('#FFFFFF',True)))
        self.assertTrue(line_changes(*frames(),svg(tag='rect')))

    def test_honour_transform_and_ambiguous_background(self):
        a,b = frames()
        for extra in ['transform="translate(5,2)"','visibility="hidden"','style="display:none"']:
            self.assertFalse(line_changes(a,b,svg(extra=extra)))
        self.assertFalse(line_changes(*frames('#171717','#191919'),svg()))

    def test_invalid_and_unsupported_sources(self):
        for data in (b'',b'<svg>',svg().replace(b'2,4',b'nan'),svg().replace(b'59',b'1e300'),
                     svg().replace(b'380',b'-2'),svg().replace(b'1280',b'0'),
                     svg().replace(b'svg ',b'svg transform="scale(2)" ')):
            self.assertFalse(list(candidates(data)))

if __name__=='__main__':
    unittest.main()
