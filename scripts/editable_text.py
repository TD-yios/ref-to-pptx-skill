"""Keep one ordinary editing unit in one native text shape, from SVG to delivery."""
from collections import Counter, defaultdict
from dataclasses import dataclass
import json
import math
import re
import xml.etree.ElementTree as ET

from project_state import Q

FLOW = 'data-ref-flow'
P = '{http://schemas.openxmlformats.org/presentationml/2006/main}'
A = '{http://schemas.openxmlformats.org/drawingml/2006/main}'
ALIGN = ('font-family', 'font-weight', 'font-style', 'fill', 'text-anchor', 'letter-spacing')
START = re.compile(r'^(?:[•·●▪◆▶▸★–—*]|[-+]\s|\(?\d{1,3}[.)、]|[（(][一二三四五六七八九十\d]+[）)])')
END = re.compile(r'[。！？：；.!?;:][”’」』）)]?$')


def compact(value):
    return ''.join(value.split())


def _px(raw):
    try:
        value = float(raw.strip().removesuffix('px'))
        if math.isfinite(value):
            return value
    except (ValueError, AttributeError):
        pass
    return None


def _name(node):
    return next((node.get(k).strip() for k in ('data-pptx-shape-name', 'id', 'data-name')
                 if node.get(k, '').strip()), '')


@dataclass(frozen=True)
class Block:
    name: str
    value: str
    flow: str
    lines: int
    original: str = ''


def _live_text(parent, inherited=None, transforms=()):
    if parent.tag in {Q+'defs', Q+'symbol', Q+'mask', Q+'clipPath', Q+'pattern', Q+'marker'}:
        return
    if (parent.get('data-pptx-native') or parent.get('data-pptx-replace-with')) in ('chart', 'table'):
        return
    if FLOW in parent.attrib and parent.tag != Q+'text':
        raise ValueError(f'{FLOW} belongs on one SVG text, not a group or an individual line')
    attrs = dict(inherited or {})
    attrs.update(parent.attrib)
    if attrs.get('display') == 'none' or attrs.get('visibility') == 'hidden':
        return
    if parent.get('transform'):
        transforms += (parent.get('transform'),)
    if parent.tag == Q+'text':
        if any(FLOW in elt.attrib for elt in parent.iter() if elt is not parent):
            raise ValueError(f'{FLOW} belongs on the whole text, not a tspan')
        yield parent, attrs, transforms
        return
    for child in parent:
        yield from _live_text(child, attrs, transforms)


def _line_count(node, where, flow):
    """Absolute-y and shifted-x line tspans may become separate shapes during export."""
    count = int(bool((node.text or '').strip()))
    if not count and len(node) == 1:
        return 1
    dy = None
    for span in node:
        if span.tag != Q+'tspan':
            continue
        first = not count
        x, delta = span.get('x'), _px(span.get('dy', '0'))
        if not first and x is None and delta == 0 and 'y' not in span.attrib:
            continue  # inline emphasis
        if ('y' in span.attrib or _px(span.get('dx', '0')) != 0
                or (x is not None and _px(x) != _px(node.get('x', '0')))
                or (not first and x is None)
                or delta is None or (delta != 0 if first else delta <= 0)):
            if flow or 'y' in span.attrib or delta:
                raise ValueError(f'{where}: a positioned line can split into multiple text frames. '
                                 'Use one <text> with matching x and positive dy for continuations. '
                                 'Keep independently positioned labels in separate text elements.')
        if flow == 'wrap' and not first:
            if dy is not None and abs(delta - dy) > .5:
                raise ValueError(f'{where}: use even leading in one flowing paragraph')
            dy = delta
        count += 1
    return max(1, count)


def _check_column(column, content, page):
    """Report likely splits, never merge by proximity or color."""
    column.sort(key=lambda r: r[0])
    for left, right in zip(column, column[1:]):
        y, size, first = left
        y2, size2, second = right
        if abs(size - size2) > .1 or not (.82 * size <= y2 - y <= 2.1 * size):
            continue
        a, b = first.value, second.value
        if START.match(a) or START.match(b):
            continue
        combined = compact(a + b)
        backed = any(combined in entry for entry in content)
        # Separate captions, stacked data labels and headings often align.
        # Without a matching authored sentence require prose and a continuation.
        prose = (len(compact(a)) >= 10 and len(compact(b)) >= 4
                 and not END.search(a)
                 and (re.search(r'[\u3400-\u9fff]{2}', a) or re.search(r'[A-Za-z]{2,}\s+[A-Za-z]', a))
                 and (re.search(r'[，。！？、,;?！；]', a+b) or re.match('[a-z]', b)))
        if (backed and len(combined) >= 8) or prose:
            raise ValueError(
                f'Page {page}: possible paragraph split between {first.name or a[:12]!r} and '
                f'{second.name or b[:12]!r}. Use one <text data-ref-flow="wrap"> with x/dy tspans. '
                'For independently anchored labels mark the individual text data-ref-flow="label".')


def blocks(svg, page, content=()):
    """Check source boundaries before drawing. Verify eligible blocks after export."""
    expected, columns = [], defaultdict(list)
    entries = {compact(text): text.strip() for text in content if isinstance(text, str)}
    names = Counter()
    for node, attrs, transforms in _live_text(svg):
        value = ''.join(node.itertext()).strip()
        if not value:
            continue
        name = _name(node)
        names[name] += 1
        flow = node.get(FLOW, '')
        where = f'Page {page}, text {name or value[:12]!r}'
        if FLOW in node.attrib and (flow not in ('wrap', 'fixed', 'label') or not name):
            raise ValueError(f'{where}: use {FLOW}="wrap", "fixed" or "label" with a unique id')
        lines = _line_count(node, where, flow)
        copy = compact(value)
        if lines > 1 and flow != 'fixed' and copy not in entries:
            # Do not turn a separately planned takeaway into the final line
            # of a body paragraph. Inline emphasis stays in the same frame.
            for span in node:
                if span.tag == Q+'tspan' and (_px(span.get('dy')) or 0) > 0:
                    suffix = compact(''.join(span.itertext()))
                    if (suffix and copy.endswith(suffix) and suffix in entries
                            and copy[:-len(suffix)] in entries):
                        raise ValueError(f'{where}: the last line is a separately planned text block. '
                                         'Give it its own frame or plan a single continuous paragraph.')
        block = Block(name, value, flow, lines, entries.get(copy, ''))
        if flow or lines > 1:
            expected.append(block)
        if flow == 'label' or lines > 1:
            continue
        x = _px(node.get('x', '0'))
        y = _px(node.get('y'))
        size = _px(attrs.get('font-size', '16'))
        if x is not None and y is not None and size and size > 0:
            style = tuple(attrs.get(key, '').strip().casefold() for key in ALIGN)
            columns[transforms, round(x, 1), style].append((y, size, block))
    for col in columns.values():
        _check_column(col, entries, page)
    for block in expected:
        if block.name and names[block.name] != 1:
            raise ValueError(f'Page {page}: duplicate text frame name {block.name!r}')
    return expected


def requests(root, pages):
    path = root/'project/plan.json'
    planned = ({s['id']: s.get('content', []) for s in json.loads(path.read_bytes())['slides']}
               if path.is_file() else {})
    by_page = {}
    for page in pages:
        number = page['page']
        expected = blocks(ET.parse(root/page['svg']).getroot(), number, planned.get(page.get('id'), []))
        if expected:
            by_page[number] = expected
    return by_page


def _native(block, bodies, used, page):
    suitable = []
    for name, body in bodies:
        if body in used or (block.name and name != block.name):
            continue
        text = ''.join(t.text or '' for t in body.iter(A+'t'))
        if compact(text) == compact(block.value):
            suitable.append(body)
    if not suitable or (block.name and sum(n == block.name for n, _ in bodies) != 1):
        raise ValueError(f'Page {page}: {block.name or block.value[:16]!r} must be complete '
                         'in ONE native, editable text frame. A group of lines is not a paragraph.')
    used.add(suitable[0])
    return suitable[0]


def _bodies(slide):
    for shape in slide.iter(P+'sp'):
        name = shape.find(P+'nvSpPr/'+P+'cNvPr')
        body = shape.find(P+'txBody')
        if name is not None and body is not None:
            yield name.get('name', ''), body


def _merge_equal_runs(para):
    """A few readers wrap at run boundaries before considering CJK line breaks."""
    previous = None
    for child in list(para):
        if child.tag != A+'r' or [k.tag for k in child] not in ([A+'rPr', A+'t'], [A+'t']):
            previous = None
            continue
        text = child.find(A+'t')
        # Compare every run property, including language and link targets.
        style = (child.attrib, text.attrib, ET.tostring(child[0]) if len(child) == 2 else None)
        if previous and previous[0] == style:
            previous[1].text = (previous[1].text or '') + (text.text or '')
            para.remove(child)
        else:
            previous = style, text


def _wrap(body, block, page):
    """Release only converter-inserted line breaks inside a new prose frame."""
    paragraphs = body.findall(A+'p')
    props = body.find(A+'bodyPr')
    err = f'Page {page}, {block.name}: expected one ordinary paragraph with consistent leading'
    if len(paragraphs) != 1 or props is None:
        raise ValueError(err)
    para = paragraphs[0]
    if any(el.tag not in (A+'pPr', A+'r', A+'br', A+'endParaRPr') for el in para):
        raise ValueError(err)
    children = list(para)
    breaks = [i for i, child in enumerate(children) if child.tag == A+'br']
    if len(breaks) != block.lines - 1:
        raise ValueError(err)
    # A direct single-slide conversion may have no plan. Preserve an authored
    # gap at a visual line break, but never turn XML indentation into spaces.
    sample = block.original or block.value
    pattern = r'\s+' if block.original else r'(?<=\S)[ \u00a0\u3000]+(?=\S)'
    spaces = {len(compact(sample[:m.start()])) for m in re.finditer(pattern, sample)}
    for i in breaks:
        if not 0 < i < len(children)-1:
            raise ValueError(err)
        left = children[i-1].find(A+'t')
        right = children[i+1].find(A+'t')
        if left is None or not left.text or right is None or not right.text:
            raise ValueError(err)
        # Preserve an explicit word gap, never insert spaces between Chinese
        # glyphs. Keep native runs (including their hyperlinks and formatting).
        offset = sum(len(compact(t.text or '')) for r in children[:i] for t in r.iter(A+'t'))
        gap = offset in spaces or (not block.original and
               re.search(r'[a-zA-Z][.,;:!?]?$', left.text) and re.match('[a-zA-Z0-9]', right.text))
        if gap and not left.text[-1].isspace() and not right.text[0].isspace():
            left.text += ' '
        para.remove(children[i])
    _merge_equal_runs(para)
    props.set('wrap', 'square')
    ppr = para.find(A+'pPr')
    if ppr is not None and re.search(r'[\u3400-\u9fff]', block.value):
        for attr in ('eaLnBrk', 'hangingPunct'):
            if attr not in ppr.attrib:
                ppr.set(attr, '1')
    fit = props.find(A+'spAutoFit')
    if fit is not None:
        fit.tag = A+'noAutofit'


def prepare_new_slide(slide, expected, page):
    """Only called on unpublished converter output. Never guess which frames to combine."""
    bodies, used = list(_bodies(slide)), set()
    for block in expected:
        if block.flow == 'wrap':
            _wrap(_native(block, bodies, used, page), block, page)


def verify_slide(slide, expected, page):
    bodies, used = list(_bodies(slide)), set()
    for block in expected:
        body = _native(block, bodies, used, page)
        if block.flow == 'wrap':
            props = body.find(A+'bodyPr')
            if (props is None or props.get('wrap') != 'square'
                    or len(body.findall(A+'p')) != 1 or body.find('.//'+A+'br') is not None):
                raise ValueError(f'Page {page}: {block.name} needs continuous text and automatic wrap')
        if block.flow == 'fixed':
            lines = len(body.findall(A+'p')) + len(body.findall('.//'+A+'br'))
            if lines != block.lines:
                raise ValueError(f'Page {page}: {block.name} lost intentional line breaks')
    return dict(page=page, frames=len(used),
                reflow=sum(b.flow == 'wrap' for b in expected))
