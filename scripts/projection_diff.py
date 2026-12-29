"""Surface changes between actual HTML and slide renders. Never award a visual pass.

Local inputs stay read-only. A missing caption can leave the XML and even its
position unchanged. Compare what was rendered, then ask a reader to decide
whether the difference matters. This tool does not perform OCR or score beauty.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path


def load_frame(path):
    from PIL import Image
    with Image.open(path) as original:
        original.load()
        if 'A' in original.getbands() or 'transparency' in original.info:
            im = original.convert('RGBA')
            white = Image.new('RGB', im.size, 'white')
            white.paste(im, mask=im.getchannel('A'))
            return white
        return original.convert('RGB')


def pixel_changes(before, after):
    """Compare co-located colour fields allowing a narrow tolerance for font rendering."""
    from PIL import Image, ImageChops, ImageFilter
    if abs((before.width/before.height)/(after.width/after.height) - 1) > .006:
        raise ValueError('Render aspect ratios differ. Check the slide size, letterboxing or cropping first.')
    width = min(360, before.width, after.width)
    height = max(1, round(before.height*width/before.width))
    def shrink(im):
        return im.resize((width,height), Image.Resampling.LANCZOS).filter(ImageFilter.GaussianBlur(.72))
    a, b = shrink(before), shrink(after)
    def residual(a, b):
        hi, lo = b.filter(ImageFilter.MaxFilter(3)), b.filter(ImageFilter.MinFilter(3))
        channels = ImageChops.lighter(ImageChops.subtract(a,hi),ImageChops.subtract(lo,a)).split()
        return ImageChops.lighter(channels[0],ImageChops.lighter(*channels[1:]))
    return residual(a,b), residual(b,a)


def fraction(mask, threshold):
    return sum(mask.histogram()[threshold:]) / (mask.width*mask.height)


def normalized_box(rect, canvas):
    if not isinstance(rect, dict):
        return
    values = [rect.get(k) for k in ('x','y','w','h')]
    if any(type(v) not in (int,float) or not math.isfinite(v) for v in values):
        return
    x, y, w, h = values
    cw, ch = canvas
    x0, y0, x1, y1 = max(0,x/cw), max(0,y/ch), min(1,(x+w)/cw), min(1,(y+h)/ch)
    if x0 < x1 and y0 < y1:
        return (x0,y0,x1,y1)


def cut(image, box):
    x,y,r,b = box
    return image.crop((math.floor(x*image.width),math.floor(y*image.height),
                       math.ceil(r*image.width), math.ceil(b*image.height)))


def ratio_box(box):
    x,y,r,b = box
    return [round(k,4) for k in (x,y,r-x,b-y)]


def context_box(region):
    """Keep enough surrounding content to identify a label, arrow or overlapping layer."""
    def axis(start, length):
        if not (0 <= start < 1 and 0 < length <= 1 and start+length<=1.0001):
            raise ValueError('Crop coordinates must be fractions inside the slide')
        span = min(1,max(.24, length*1.55))
        first = max(0,min(start+(length-span)/2,1-span))
        return first,min(1,first+span)
    x,y,w,h = region
    l,r = axis(x,w)
    t,b = axis(y,h)
    return l,t,r,b


def preview_crop(before, after, region):
    from PIL import Image
    a,b = [cut(im,context_box(region)) for im in (before,after)]
    scale = min(1,480/a.width,340/a.height,b.width/a.width,b.height/a.height)
    w,h = max(1,round(a.width*scale)),max(1,round(a.height*scale))
    result = Image.new('RGB',(2*w+8,h),'#d2d4d1')
    for i,part in enumerate([a,b]):
        result.paste(part.resize((w,h),Image.Resampling.LANCZOS),((w+8)*i,0))
    return result


def save_crops(folder, page, before, after, result):
    """Optional reduced left/right previews. Never replace a screenshot or a previous review."""
    from io import BytesIO
    if not result.get('inspect'):
        return []
    boxes = [r['region'] for r in result.get('line_changes',[])][:1]
    boxes += [r['region'] for r in result.get('hotspots',[])][:2-len(boxes)]
    if result.get('peak_region'):
        boxes.append(result['peak_region'])
    written = []
    for region in boxes:
        stream = BytesIO()
        preview_crop(before,after,region).save(stream,'PNG')
        data = stream.getvalue()
        folder.mkdir(exist_ok=True,parents=True)
        target = folder / f"{page:02}-{hashlib.sha256(data).hexdigest()[:16]}.png"
        try:
            with target.open('xb') as out:
                out.write(data)
        except FileExistsError:
            if target.is_symlink() or not target.is_file() or target.read_bytes() != data:
                raise ValueError(f'Existing preview differs. Choose a fresh crop folder: {target}')
        if str(target) not in written:
            written.append(str(target))
    return written


def compare(before, after, *, bounds=None, canvas=None, svg=None):
    """Give locations, not verdicts. Preserve direction for investigation."""
    from PIL import ImageChops
    if canvas is None:
        canvas = before.size
    if (not isinstance(canvas, (list,tuple)) or len(canvas)!=2 or
            not all(type(v) in (int,float) and math.isfinite(v) and v>0 for v in canvas)):
        raise ValueError('Expected a positive width and height for the HTML measurement canvas')
    outgoing, incoming = pixel_changes(before,after)
    delta = ImageChops.lighter(outgoing,incoming)
    hints = []
    for ident, box in (bounds or {}).items():
        region = normalized_box(box,canvas)
        if not region or not isinstance(ident,str):
            continue
        # Small labels need their own test even when the page average is almost unchanged.
        left = cut(outgoing,region)
        right = cut(incoming,region)
        if min(left.size)<3 or left.width*left.height<25:
            continue
        missing = fraction(left,36)
        new = fraction(right,36)
        if max(missing,new) >= .085 and (min(missing,new)<.55*max(missing,new)
                                        or max(missing,new)>=.24):
            hints.append({'id':ident,'region':ratio_box(region),
                          'html_only':round(missing,4),'ppt_only':round(new,4)})
    # Include broad changes away from text. Each tile covers 1/8 x 1/5 of
    # the picture. Half-overlap avoids missing a change across a tile edge.
    peak, target = 0, None
    for x in range(15):
        for y in range(9):
            box = (x/16,y/10,(x+2)/16,(y+2)/10)
            severity = fraction(cut(delta,box),42)
            if severity > peak:
                peak, target = severity, box
    hints.sort(key=lambda h:max(h['html_only'],h['ppt_only']),reverse=True)
    broad = fraction(delta,42)
    result = dict(inspect=bool(hints) or peak>=.13 or broad>=.025,
                changed_fraction=round(broad,5),peak_fraction=round(peak,4),
                peak_region=ratio_box(target) if target and peak>=.05 else None,
                hotspots=hints[:6])
    if svg:
        from projected_keys import line_changes
        changes = line_changes(before,after,svg)
        if changes:
            result.update(inspect=True,line_changes=changes)
    return result


def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def page_map(report):
    rows = report.get('pages',[])
    if (not isinstance(rows,list) or not rows or not all(isinstance(row,dict) and
            type(row.get('page')) is int and row['page']==i for i,row in enumerate(rows,1))):
        raise ValueError('Use ordered, complete render reports, one entry per slide')
    if report.get('status')!='passed':
        raise ValueError('Resolve the render report failure before comparing screenshots')
    return rows

def compare_project(root, crops=None):
    """Use the same render lineage checks as the existing review, including file hashes."""
    from project_state import checked, read
    from review_evidence import page_evidence
    root = Path(root).resolve()
    build = read(root/'build.json')
    sources = page_evidence(root, build, 'html')
    targets = page_evidence(root, build, 'ppt')
    pages = page_map(read(root/'preview-report.json'))
    results = []
    for item in pages:
        page = item['page']
        before = root/'screenshots'/f'{page:02}.png'
        after = root/'ppt-render'/f'{page:02}.png'
        layout = item.get('layout') or {}
        bounds = {k:v for k,v in layout.get('bounds',{}).items()
                  if isinstance(v,dict) and ('baseline' in v or 'anchorX' in v)}
        left, right = load_frame(before),load_frame(after)
        source = build['pages'][page-1]
        svg = None
        if source.get('svg') and source.get('svg_sha256'):
            svg = checked(root,source['svg']).read_bytes()
            if hashlib.sha256(svg).hexdigest()!=source['svg_sha256']:
                raise ValueError(f'Slide {page} uses an outdated SVG. Refresh before checking its geometry.')
        entry = compare(left,right,bounds=bounds,canvas=build.get('canvas'),svg=svg)
        a,b = sources[str(page)]['screenshot_sha256'],targets[str(page)]['screenshot_sha256']
        if sha(before)!=a or sha(after)!=b:
            raise ValueError(f'Slide {page} changed during comparison. Render again.')
        if crops is not None:
            entry['crops'] = save_crops(crops,page,left,right,entry)
        results.append(dict(page=page,html_sha256=a,ppt_sha256=b,**entry))
    return dict(inspect_pages=[r['page'] for r in results if r['inspect']],
                pages=results,visual_review_required=True)


def review_notice(root):
    """Advisory only. Keep the reader's independent first pass and checklist schema unchanged."""
    try:
        result=compare_project(root)
    except (ImportError, KeyError, AttributeError, OSError, ValueError, TypeError, RuntimeError) as exc:
        return f'Render comparison unavailable ({exc}). Inspect each HTML/PPT pair manually.'
    if not result['inspect_pages']:
        return ''
    areas=[]
    for row in result['pages']:
        if not row['inspect']:
            continue
        hints=row.get('line_changes') or row['hotspots']
        box=hints[0]['region'] if hints else row['peak_region']
        areas.append(str(row['page']) + (' '+str(box) if box else '')
                     + (' (check line pattern)' if row.get('line_changes') else ''))
    return ('Inspect changed regions after the independent read. Page [x,y,width,height] in slide fractions: '
            + ' | '.join(areas) + '. Check foregrounds, titles and labels in both renders. This is not a verdict.')


def replacement_delta(before,after,boxes):
    """Locate strong pixel changes beyond the planned editing areas, including gutters.

    Both frames must come from the same renderer, scale and page. The allowed
    area is the design slot (a panel, strip or label) rather than the text box.
    An unflagged edit can still cover a photo or remove important words.
    """
    from PIL import ImageChops,ImageDraw
    if before.size!=after.size or not boxes:
        raise ValueError('Use same-size renders and at least one pixel rectangle')
    width,height=before.size
    for box in boxes:
        if (not isinstance(box,(list,tuple)) or len(box)!=4 or any(type(x) is not int for x in box)):
            raise ValueError('Each edit box needs four integer pixels: left top width height')
        x,y,w,h=box
        if min(x,y)<0 or min(w,h)<=0 or x+w>width or y+h>height:
            raise ValueError('Keep every edit box inside the actual slide area')
    r,g,b=ImageChops.difference(before.convert('RGB'),after.convert('RGB')).split()
    mask=ImageChops.lighter(ImageChops.lighter(r,g),b).point([0]*33+[255]*223)
    bounds=mask.getbbox()
    changed=mask.histogram()[255]
    edges=[] if not bounds else [label for label,v,limit in
        zip(('left','top','right','bottom'),bounds,(0,0,width,height)) if v==limit]
    draw=ImageDraw.Draw(mask)
    for x,y,w,h in boxes:
        draw.rectangle((x,y,x+w-1,y+h-1),fill=0)
    return dict(size_px=before.size,edit_boxes_px=boxes,changed_pixels=changed,
                outside_pixels=mask.histogram()[255],outside_bbox_ltrb_px=mask.getbbox(),
                reaches_slide_edges=edges,channel_delta_above=32)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--out', type=Path, help='Existing verified local build directory')
    mode.add_argument('--pair', nargs=2, type=Path, metavar=('HTML','PPT'),help='Compare two actual screenshots')
    parser.add_argument('--svg', type=Path, help='Optional matching local page SVG for --pair to locate dashed lines')
    parser.add_argument('--edit-box-px', action='append', type=int, nargs=4, metavar=('X','Y','W','H'),
                        help='For --pair, locate changes outside this slot. Repeat for other intended areas.')
    parser.add_argument('--crops', type=Path, metavar='DIRECTORY',
                        help='Save reduced comparison crops for flagged areas (HTML left, PPT right)')
    args=parser.parse_args()
    if args.svg and not args.pair:
        parser.error('--svg is only for --pair. The project already supplies each verified SVG.')
    if args.edit_box_px and not args.pair:
        parser.error('--edit-box-px compares the before/after renders of one edited slide with --pair')
    try:
        if args.pair:
            left,right=args.pair
            a,b=load_frame(left),load_frame(right)
            report=dict(visual_review_required=True,**compare(a,b,svg=args.svg.read_bytes() if args.svg else None))
            if args.edit_box_px:
                report['replacement'] = replacement_delta(a,b,args.edit_box_px)
            if args.crops is not None:
                report['crops'] = save_crops(args.crops,1,a,b,report)
        else:
            report=compare_project(args.out, args.crops)
        print(json.dumps(report,ensure_ascii=False,indent=2))
    except (ValueError,TypeError,OSError,KeyError,ImportError) as exc:
        parser.exit(1,str(exc)+'\n')


if __name__=='__main__':
    main()
