"""Advisory comparison of straight dash samples in two actual slide renders.

Use only visible strokes in untransformed coordinates. Raster figures, curves
and ambiguous samples still need the reader's check against the real legend.
"""
import math
import re
import xml.etree.ElementTree as ET


def sample(line, image, canvas):
    """Measure breaks across the stroke, relative to the background on both sides."""
    from PIL import ImageColor
    x, y, endx, endy, width, color = line
    vertical = endx == x
    if vertical:
        x, y, endx, endy = y, x, endy, endx
    if y != endy:
        return
    a,b = image.size[::-1] if vertical else image.size
    cw,ch = canvas[::-1] if vertical else canvas
    x, endx = sorted((x, endx))
    if not (0 <= x < endx <= cw and 0 < y < ch and 0 < width <= 12):
        return
    start,stop = math.ceil(x/cw*a),math.floor(endx/cw*a)
    center = round(y/ch*b-.5)
    band = max(1,math.ceil(width/ch*b/2))
    if start+14>stop or center-band<3 or center+band>=b-3:
        return
    ink = ImageColor.getrgb(color)
    def distance(i,j):
        loc = (j,i) if vertical else (i,j)
        return max(abs(p-q) for p,q in zip(ink,image.getpixel(loc)))
    bits = []
    for i in range(start,stop):
        bg = min(distance(i,center-band-3),distance(i,center+band+3))
        if bg < 36:
            return
        near = min(distance(i,j) for j in range(center-band,center+band+1))
        bits.append(near<=.65*bg)
    cover = sum(bits)/len(bits)
    gaps = sum(not u and v for u,v in zip(bits,bits[1:]))
    if cover >= .95 and gaps < 2:
        return 'continuous'
    if .08 <= cover < .90 and gaps >= 2:
        return 'broken'
    if cover <= .015:
        return 'not located'


def candidates(svg):
    """Deliberately exclude transformed or inherited geometry, not guesses about its position."""
    if b'stroke-dasharray' not in svg or b'<!DOCTYPE' in svg.upper():
        return
    try:
        root = ET.fromstring(svg)
        x0,y0,cw,ch = map(float, root.get('viewBox','').split())
    except (ValueError,ET.ParseError,LookupError):
        return
    if x0 or y0 or not all(0 < z <= 10000 for z in (cw,ch)):
        return
    parents = {child:node for node in root.iter() for child in node}
    def usable(node):
        while node is not None:
            if (node.get('transform') or node.get('style') or node.get('display')=='none'
                    or node.get('visibility')=='hidden' or node.tag.rsplit('}',1)[-1] not in ('svg','g','line','rect')
                    or (node is not root and node.tag.rsplit('}',1)[-1]=='svg')):
                return False
            node = parents.get(node)
        return True
    number = 0
    for el in root.iter():
        tag = el.tag.rsplit('}',1)[-1]
        if tag not in ('line','rect') or not el.get('stroke-dasharray') or not usable(el):
            continue
        color = el.get('stroke','')
        if not re.fullmatch(r'#[0-9a-fA-F]{6}',color):
            continue
        try:
            pattern = [float(n) for n in re.split(r'[ ,]+',el.get('stroke-dasharray').strip())]
            if not all(math.isfinite(n) and n>0 for n in pattern):
                continue
            width = float(el.get('stroke-width','1'))
            if tag=='line':
                x,y,r,b = (float(el.get(k,'0')) for k in ('x1','y1','x2','y2'))
            else:
                x,y,w,h = (float(el.get(k,'0')) for k in ('x','y','width','height'))
                pad = max(float(el.get('rx',el.get('ry','0'))),width*2)
                if w-2*pad < 16 or h < 10:
                    continue
                x,r,b = x+pad,x+w-pad,y
        except ValueError:
            continue
        if not all(math.isfinite(n) for n in (x,y,r,b,width)):
            continue
        if not (0<=min(x,r)<=max(x,r)<=cw and 0<=min(y,b)<=max(y,b)<=ch):
            continue
        number += 1
        yield el.get('id') or 'stroke-'+str(number), (x,y,r,b,width,color), (cw,ch)
        if number>=128:
            break



def line_changes(before, after, svg):
    """Identify a change of apparent encoding, never decide which renderer is correct."""
    changes = []
    for name,line,canvas in candidates(svg):
        cw,ch = canvas
        if abs((before.width/before.height)/(cw/ch)-1)>.006:
            continue
        a,b = (sample(line,image,canvas) for image in (before,after))
        if not a or not b or a==b or 'broken' not in (a,b):
            continue
        x,y,r,bottom,w,_ = line
        pad = max(3,w*2)
        x0,y0 = max(0,min(x,r)-pad),max(0,min(y,bottom)-pad)
        x1,y1 = min(cw,max(x,r)+pad),min(ch,max(y,bottom)+pad)
        changes.append(dict(id=name,before=a,after=b,
            region=[round(v,5) for v in (x0/cw,y0/ch,(x1-x0)/cw,(y1-y0)/ch)]))
    return changes
