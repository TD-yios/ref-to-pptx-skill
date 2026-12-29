"""Review the visible typography, background and composition of an information slide."""
from math import dist, isfinite
import re

from information_density import primary_reference, words
from reference_fidelity import require_region


EDGES = {'left', 'right', 'centerX', 'anchorX', 'baseline'}
TREATMENTS = {'colour-fields', 'gradient', 'texture', 'underlay'}


def evidence(slide, svg, bounds, contract, page, screen, canvas):
    prefix = f'p{page}-'
    text = {}
    samples = {}
    numbered = {}
    role_boxes = {}
    foreground = []
    picture_regions = []
    grounds = {node for el in svg.iter() if el.get('data-pptx-role') == 'background' for node in el.iter()}
    parents = {child: el for el in svg.iter() for child in el}
    w, h = canvas
    for el in svg.iter():
        native = el.get('data-pptx-native') or el.get('data-pptx-replace-with')
        tag = el.tag.rsplit('}', 1)[-1]
        if el in grounds or (tag not in ('text', 'image') and not native):
            continue
        anchor = el
        while not anchor.get('id') and anchor in parents:
            anchor = parents[anchor]
        box = bounds.get(anchor.get('id'))
        if box:
            frame = [box['x']/w, box['y']/h, box['w']/w, box['h']/h]
            foreground.append(frame)
            if native or tag == 'image':
                picture_regions.append(frame)
    for el in svg.iter('{http://www.w3.org/2000/svg}text'):
        ident = el.get('id')
        box = bounds.get(ident)
        phrase = ''.join(el.itertext()).strip()
        if box and phrase:
            key = ident.removeprefix(prefix)
            text[key] = text_edges(box)
            samples[key] = phrase
            role = (el.get('font-family'), el.get('font-size'), el.get('data-ref-font-trial'))
            role_boxes.setdefault(role, []).append(box)
            prefix_number = re.match(r'^([①-⑳]|[（(]\d+[）)]|\d+[、.)])\s*(.*)$', phrase)
            if prefix_number and prefix_number[2] and not re.match('[①-⑳]', prefix_number[2]):
                numbered.setdefault(role, set()).add(prefix_number[1])
    groups = []
    named = {el.get('id', '').removeprefix(prefix): el for el in svg.iter() if el.get('id')}
    for rule in contract.get('rules', []):
        ids = [item.removeprefix(prefix) for item in rule.get('items', [])]
        edge = rule.get('edge')
        if rule.get('kind') != 'align' or edge not in EDGES or len(ids) < 2:
            continue
        members = []
        for key in ids:
            if key in samples:
                members.append([key])
                continue
            el = named.get(key)
            box = bounds.get(el.get('id')) if el is not None else None
            if not box or el.tag.rsplit('}',1)[-1] != 'g':
                break
            children = [child.get('id','').removeprefix(prefix) for child in el.iter('{http://www.w3.org/2000/svg}text')]
            if not children or any(i not in samples for i in children):
                break
            expected = text_edges(box)
            if expected[edge] is None:
                break
            text[key] = expected
            members.append([key] + [i for i in children if text[i][edge] is not None
                           and abs(text[i][edge]-expected[edge]) <= 2])
        if len(members) == len(ids):
            groups.append({'ids': ids, 'members': members, 'edge': edge})
    return {'screen': str(screen), 'canvas': canvas, 'text_edges': text, 'type_samples': samples,
            'foreground': foreground, 'picture_regions': picture_regions,
            'likely_peers': any(repeated_axis(boxes) for boxes in role_boxes.values()),
            'numbered_peers': any(len(numbers) > 1 for numbers in numbered.values()),
            'aligned_groups': groups,
            'reference': primary_reference(slide), 'flat_basis': slide.get('flat_background_basis')}


def text_edges(box):
    return {'left': box['x'], 'right': box['x']+box['w'], 'top': box['y'], 'centerX': box['x']+box['w']/2,
            'anchorX': box.get('anchorX'), 'baseline': box.get('baseline'), 'height': box['h']}


def repeated_axis(boxes):
    # Three spatially separated siblings on one row/rail deserve a look even if the
    # author omitted their contract. Consecutive lines in one paragraph do not qualify.
    for axis, other in (('x','y'), ('y','x')):
        for box in boxes:
            scale = max(1, box['h'])
            locations = sorted(b[other] for b in boxes if abs(b[axis]-box[axis]) < .35*scale)
            # Adjacent lines form one paragraph, however many lines it contains.
            if sum(b-a > 2.25*scale for a, b in zip(locations, locations[1:])) >= 2:
                return True
    return False

def region(value):
    try:
        require_region(value, 'visible region')
        return True
    except ValueError:
        return False


def compared_regions(pair):
    return isinstance(pair, list) and len(pair) == 2 and all(region(r) for r in pair) and pair[0] != pair[1]


def covers_members(group, edge, ids):
    if edge != group['edge']:
        return False
    owners = {alias: n for n, aliases in enumerate(group['members']) for alias in aliases}
    return all(i in owners for i in ids) and len({owners[i] for i in ids}) == len(ids)


def alignment_seen(item, row):
    if not region(item.get('region')) or not words(item.get('observation')):
        return False
    if item.get('mode') == 'no-peers':
        return not (row['aligned_groups'] or row['numbered_peers'] or row['likely_peers']) and bool(words(item.get('basis')))
    ids = item.get('ids')
    if (not isinstance(ids, list) or len(ids) < 2 or any(not isinstance(i, str) or i not in row['text_edges'] for i in ids)
            or len(set(ids)) != len(ids)):
        return False
    if item.get('mode') in ('intentional-offset','separate-roles'):
        return bool(words(item.get('basis'))) and compared_regions(item.get('attachments'))
    edge = item.get('edge')
    if item.get('mode') != 'aligned' or edge not in EDGES:
        return False
    # Browser checks the declared group, with any explicit per-glyph optical offsets.
    # The independent reader still has to locate and inspect the same group on the exported screen.
    if not any(covers_members(group, edge, ids) for group in row['aligned_groups']):
        return False
    marks = item.get('positions')
    if (not isinstance(marks, list) or len(marks) != len(ids)
            or any(type(v) not in (int, float) or not isfinite(v) or not 0 <= v <= 1 for v in marks)):
        return False
    axis = 1 if edge == 'baseline' else 0
    start, extent = item['region'][axis], item['region'][axis+2]
    dimension = row['canvas'][axis]
    tolerance = max(2 / dimension, .002)
    for ident, mark in zip(ids, marks):
        target = row['text_edges'][ident]
        if target[edge] is None or abs(mark*dimension-target[edge]) > max(3, target['height']*.45):
            return False
    return (min(marks) >= start-tolerance and max(marks) <= start+extent+tolerance
            and max(marks)-min(marks) <= tolerance)


def background_seen(item, row):
    if not words(item.get('observation')):
        return False
    if item.get('mode') == 'flat':
        basis = row.get('flat_basis')
        return (isinstance(basis, dict) and basis.get('kind') in ('user', 'template', 'reference')
                and (basis['kind'] != 'reference' or bool(row.get('reference')))
                and bool(words(basis.get('locator'))) and bool(words(basis.get('requirement')))
                and bool(words(item.get('confirmed_basis'))))
    points = item.get('points')
    if (item.get('mode') not in TREATMENTS or not isinstance(points, list) or len(points) != 2
            or any(not isinstance(p, list) or len(p) != 2 or any(type(v) not in (int, float)
                   or not isfinite(v) or not 0 <= v <= 1 for v in p) for p in points) or points[0] == points[1]):
        return False
    if any(x <= px <= x+w and y <= py <= y+h for px, py in points for x, y, w, h in row['foreground']):
        return False
    # Sample bare ground at its native projection size. A flat swatch or compression noise
    # cannot establish a visible treatment. The reader judges scale, subject and legibility.
    from PIL import Image, ImageStat
    with Image.open(row['screen']) as image:
        w, h = image.size
        radius = max(2, round(min(w, h)*.008))
        patches = []
        for x, y in points:
            cx, cy = round(x*(w-1)), round(y*(h-1))
            box = (max(0,cx-radius), max(0,cy-radius), min(w,cx+radius+1), min(h,cy+radius+1))
            patches.append(ImageStat.Stat(image.crop(box).convert('RGB')))
    if dist(patches[0].median, patches[1].median) >= 6:
        return True
    return item['mode'] in ('texture', 'underlay') and any(max(p.stddev) >= 4 for p in patches)


def observed(note, row):
    if note.get('status') != 'passed':
        return True
    alignment, lettering, background, composition = (note.get(k) for k in ('alignment', 'lettering', 'background', 'composition'))
    if not all(isinstance(part, dict) for part in (alignment, lettering, background, composition)):
        return False
    if not alignment_seen(alignment, row) or not background_seen(background, row):
        return False
    if not region(lettering.get('region')) or not words(lettering.get('observation')):
        return False
    if 'id' in lettering:
        sample = words(lettering.get('sample'))
        key = str(lettering.get('id'))
        if not sample or sample not in row['type_samples'].get(key, ''):
            return False
        box = row['text_edges'][key]
        w, h = row['canvas']
        x, y, rw, rh = lettering['region']
        if x*w >= box['right'] or (x+rw)*w <= box['left'] or y*h >= box['top']+box['height'] or (y+rh)*h <= box['top']:
            return False
    elif row['type_samples']:
        x, y, w, h = lettering['region']
        if not words(lettering.get('sample')) or not any(
                px <= x+w/2 <= px+pw and py <= y+h/2 <= py+ph for px, py, pw, ph in row['picture_regions']):
            return False
    if (not words(composition.get('relationship')) or not compared_regions(composition.get('regions'))
            or not words(composition.get('effect'))):
        return False
    return not row.get('reference') or compared_regions(composition.get('reference_regions'))
