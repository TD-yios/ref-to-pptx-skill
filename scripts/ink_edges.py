"""Measure the visible top and bottom of two isolated ink samples on a slide.

This is a read-only diagnostic for a specific local alignment concern. Positive
deltas mean the second sample is lower. Pixels have no concept of baselines,
overshoot, equal visual weight or deliberate stagger. Interpret in context.
"""
import argparse
import json
import math
from pathlib import Path
import re

from projection_diff import load_frame


def region(value):
    try:
        x,y,w,h=map(float,value.split(','))
    except (ValueError,AttributeError) as e:
        raise ValueError('Supply x,y,width,height as fractions of one full frame') from e
    if not (0<=x<1 and 0<=y<1 and 0<w and 0<h and x+w<=1+1e-10 and y+h<=1+1e-10):
        raise ValueError('Select a non-empty window within the slide')
    return x,y,w,h


def rgb(value):
    if not re.fullmatch(r'#?[0-9a-fA-F]{6}',value):
        raise ValueError('Use a six-digit RGB ink colour')
    return tuple(bytes.fromhex(value.lstrip('#')))


def sample(image,rect,color,tolerance=64):
    from PIL import ImageChops,Image
    x,y,w,h=rect
    left,top=math.floor(x*image.width),math.floor(y*image.height)
    right=min(image.width,math.ceil((x+w)*image.width))
    bottom=min(image.height,math.ceil((y+h)*image.height))
    crop=image.crop((left,top,right,bottom))
    if min(crop.size)<4:
        return {'warning':'window too small'}
    r,g,b=ImageChops.difference(crop,Image.new('RGB',crop.size,color)).split()
    mask=ImageChops.lighter(ImageChops.lighter(r,g),b).point([255 if i<=tolerance else 0 for i in range(256)])
    # Isolated pixels often come from antialiasing or compression.
    support=max(2,math.ceil(.006*crop.width))
    pixels=mask.tobytes()
    rows=[j for j in range(crop.height) if pixels.count(b'\xff',j*crop.width,(j+1)*crop.width)>=support]
    if not rows:
        return {'warning':'no supported rows in this colour'}
    box=mask.getbbox()
    if box[0]==0 or box[1]==0 or box[2]==crop.width or box[3]==crop.height:
        return {'warning':'ink reaches a boundary, isolate the sample or select the foreground colour'}
    return {'top':top+rows[0],'bottom':top+rows[-1],'row_support':support}


def compare(image,left,right,color,tolerance=64,width=1600):
    if not (0<=tolerance<=127 and 1<=width<=100000):
        raise ValueError('Use tolerance 0 to 127 and reference canvas width 1 to 100000')
    if (min(left[0]+left[2],right[0]+right[2])-max(left[0],right[0])>1e-10 and
            min(left[1]+left[3],right[1]+right[3])-max(left[1],right[1])>1e-10):
        raise ValueError('Choose disjoint samples')
    a,b=[sample(image,rect,color,tolerance) for rect in (left,right)]
    out={'size':image.size,'first_px':a,'second_px':b,'canvas_width':width}
    if 'warning' not in a and 'warning' not in b:
        out['second_minus_first']={e:round((b[e]-a[e])*width/image.width,2) for e in ('top','bottom')}
    return out


def inspect(paths,left,right,color,tolerance,width):
    rows=[]
    aspect=None
    for path in paths:
        image=load_frame(path)
        ratio=image.width/image.height
        if aspect is not None and abs(ratio/aspect-1)>.006:
            raise ValueError('Compare equal aspect ratios without added margins')
        aspect=ratio if aspect is None else aspect
        rows.append({'image':str(path),**compare(image,left,right,color,tolerance,width)})
    return rows


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('images',nargs='+',type=Path)
    parser.add_argument('--left',type=region,required=True,help='x,y,width,height as fractions of a full slide')
    parser.add_argument('--right',type=region,required=True)
    parser.add_argument('--ink',type=rgb,required=True,help='six hex digits, e.g. 28458A')
    parser.add_argument('--tolerance',type=int,default=64)
    parser.add_argument('--width',type=int,default=1600,help='report deltas in units of this canvas width')
    args=parser.parse_args()
    try:
        rows=inspect(args.images,args.left,args.right,args.ink,args.tolerance,args.width)
    except (ValueError,OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(rows,indent=2,ensure_ascii=False))


if __name__=='__main__':main()
