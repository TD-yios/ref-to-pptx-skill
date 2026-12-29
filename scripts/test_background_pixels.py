"""Synthetic presentation checks for the existing source-image policy, no network."""
import io
import unittest
from unittest.mock import patch
import zipfile
from PIL import Image


def sample(px, crop='', frame=(0,0,1600,900), *, group='', background=False, external=False, rotation=0):
    x,y,w,h=frame
    parts=io.BytesIO()
    with zipfile.ZipFile(parts,'w') as z:
        k='http://schemas.openxmlformats.org/'
        ns=f'xmlns:p="{k}presentationml/2006/main" xmlns:a="{k}drawingml/2006/main" xmlns:r="{k}officeDocument/2006/relationships"'
        z.writestr('ppt/presentation.xml',f'<p:presentation {ns}><p:sldIdLst><p:sldId r:id="s1"/></p:sldIdLst><p:sldSz cx="1600" cy="900"/></p:presentation>')
        z.writestr('ppt/_rels/presentation.xml.rels','<Relationships><Relationship Id="s1" Target="slides/slide1.xml"/></Relationships>')
        image_rel='Target="https://invalid.example/a.png" TargetMode="External"' if external else 'Target="../media/a.png"'
        z.writestr('ppt/slides/_rels/slide1.xml.rels',f'<Relationships><Relationship Id="im" {image_rel} Type="{k}officeDocument/2006/relationships/image"/></Relationships>')
        body=f'<a:blip r:embed="im"/><a:srcRect {crop}/><a:stretch><a:fillRect/></a:stretch>'
        picture=f'<p:pic><p:nvPicPr><p:cNvPr id="2" name="sky"/></p:nvPicPr><p:blipFill>{body}</p:blipFill><p:spPr><a:xfrm rot="{rotation}"><a:off x="{x}" y="{y}"/><a:ext cx="{w}" cy="{h}"/></a:xfrm></p:spPr></p:pic>'
        if group:picture=f'<p:grpSp><p:grpSpPr><a:xfrm>{group}</a:xfrm></p:grpSpPr>{picture}</p:grpSp>'
        bg=f'<p:bg><p:bgPr><a:blipFill>{body}</a:blipFill></p:bgPr></p:bg>' if background else ''
        slide=f'<p:sld {ns}><p:cSld>{bg}<p:spTree>{"" if background else picture}</p:spTree></p:cSld></p:sld>'
        z.writestr('ppt/slides/slide1.xml',slide)
        im=io.BytesIO()
        Image.new('L',px,128).save(im,'PNG')
        z.writestr('ppt/media/a.png',im.getvalue())
    parts.seek(0)
    return parts


class Background(unittest.TestCase):
    def inspect(self,*args,**kw):
        from background_pixels import inspect_deck
        return inspect_deck(sample(*args,**kw))

    def test_machine_counts_real_pixels(self):
        from background_pixels import minimum,source_size
        self.assertEqual(minimum((1600,900)),(1920,1080))
        self.assertEqual(minimum((900,1600)),(1080,1920))
        self.assertEqual(minimum((1024,768)),(1440,1080))
        self.assertEqual(minimum((1080,1080)),(1080,1080))
        self.assertEqual(source_size((3000,3000),(1600,900)),(3000,1687))
        self.assertEqual(source_size((3000,3000),(900,1600)),(1687,3000))

    def test_small_user_image_does_not_become_an_error(self):
        self.assertEqual(self.inspect((640,320),frame=(50,100,640,320)),[])
        self.assertEqual(self.inspect((1280,720))[0]['status'],'below-target')

    def test_crop_after_export(self):
        r=self.inspect((2560,1440),'l="15000" t="15%" r="15000" b="15%"')[0]
        self.assertEqual(r['visible_px'],[1792,1008])
        self.assertEqual(r['status'],'below-target')
        self.assertEqual(self.inspect((2560,1440),'l="12500" t="12500" r="12500" b="12500"')[0]['status'],'meets-target')

    def test_beyond_bleed_and_inset_group(self):
        outer='<a:off x="0" y="0"/><a:ext cx="1600" cy="900"/><a:chOff x="20" y="10"/><a:chExt cx="800" cy="450"/>'
        hit=self.inspect((1920,1080),frame=(20,10,800,450),group=outer)[0]
        self.assertEqual(hit['name'],'sky')
        self.assertEqual(hit['visible_px'],[1920,1080])
        self.assertEqual(self.inspect((1920,1080),frame=(-800,-450,3200,1800))[0]['visible_px'],[960,540])
        self.assertEqual(self.inspect((1920,1080),frame=(100,0,1600,900)),[])

    def test_native_slide_background(self):
        r=self.inspect((1960,1100),background=True)[0]
        self.assertEqual(r['status'],'meets-target')
        self.assertEqual(r['page'],1)

    def test_export_notice_does_not_change_report_status(self):
        from background_pixels import add_background_report
        report={'status':'passed'}
        warning=add_background_report(sample((800,450)),report)
        self.assertIn('pages 1',warning)
        self.assertEqual(report['full_slide_images'][0]['visible_px'],[800,450])
        self.assertEqual(report['status'],'passed')
        self.assertEqual(add_background_report(sample((1980,1115)),{}),'')
        with patch('background_pixels.inspect_deck',side_effect=ImportError('no reader')):
            self.assertIn('manually',add_background_report(None,{}))

    def test_no_guessing_at_rotated_tiled_or_unreadable_pictures(self):
        self.assertEqual(self.inspect((1960,1100),rotation=2700000)[0]['status'],'inspect')
        self.assertEqual(self.inspect((1960,1100),external=True)[0]['status'],'inspect')
        self.assertEqual(self.inspect((1960,1100),'r="-12000"')[0]['status'],'inspect')
        self.assertEqual(self.inspect((1960,1100),'r="60000" l="40000"')[0]['status'],'inspect')

    def test_arbitrary_canvas_and_invalid_sizes(self):
        from background_pixels import source_size,minimum
        self.assertEqual(source_size((1920,1080),(16,9)),(1920,1080))
        self.assertEqual(minimum((1600,1000)),(1728,1080))
        for args in [(0,10),(-8,5),(None,5)]:
            with self.subTest(args=args):
                with self.assertRaises(ValueError):minimum(args)


if __name__=='__main__':unittest.main()
