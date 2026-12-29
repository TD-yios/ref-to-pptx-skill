"""Expose specified child objects for editing on newly generated slides only."""
from collections import Counter
from pathlib import Path
from tempfile import NamedTemporaryFile
import xml.etree.ElementTree as ET
from zipfile import ZipFile

from project_state import Q
from verify_pptx import A, P, ordered_slides

a = '{'+A+'}'
p = '{'+P+'}'
MARKER = 'data-ref-edit-children'


def requests(svg):
    """Explicit opt-in on an unambiguous, top-level layout group."""
    counts = Counter(el.get('id') for el in svg.iter() if el.get('id'))
    selected = []
    for group in svg.iter():
        if MARKER not in group.attrib:
            continue
        key = group.get('id', '')
        if (group not in list(svg) or group.tag != Q+'g' or not key.strip() or counts[key] != 1
                or group.get(MARKER) != 'true' or group.get('data-pptx-shape-name')
                or len(group) < 2):
            raise ValueError(f'{key}: use {MARKER}="true" only on a unique direct layout group with multiple children')
        selected.append(key)
    return selected


def requested_groups(root, pages):
    result = {}
    for page in pages:
        source = (root / page['svg']).read_bytes()
        if MARKER.encode() not in source:
            continue
        groups = requests(ET.fromstring(source))
        if groups:
            result[page['page']] = groups
    return result


def plain_wrapper(group):
    """Only accept a freshly authored identity transform with no attached semantics."""
    if (group.attrib or len(group) < 4 or group[0].tag != p+'nvGrpSpPr' or group[1].tag != p+'grpSpPr'
            or any(node.tag not in (p+'grpSp',p+'pic',p+'sp') for node in list(group)[2:])):
        return False
    meta, props = group[0], group[1]
    if ([el.tag for el in meta] != [p+'cNvPr',p+'cNvGrpSpPr',p+'nvPr'] or meta.attrib
            or set(meta[0].attrib) != {'id','name'} or meta[1].attrib or meta[2].attrib
            or any(len(n) for n in meta) or len(props) != 1 or props.attrib):
        return False
    xf = props[0]
    if xf.tag != a+'xfrm' or xf.attrib or [el.tag for el in xf] != [a+k for k in ('off','ext','chOff','chExt')]:
        return False
    if (set(xf[0].attrib) != {'x','y'} or set(xf[1].attrib) != {'cx','cy'}
            or xf[0].attrib != xf[2].attrib or xf[1].attrib != xf[3].attrib or any(len(n) for n in xf)):
        return False
    try:
        return all(int(v) > 0 for v in xf[1].attrib.values())
    except ValueError:
        return False


def separate(slide, names):
    """Release inner groups in place, preserving child order, IDs and coordinate space."""
    tree = slide.find(p+'cSld/'+p+'spTree')
    if (tree is None or slide.find(p+'timing') is not None or slide.find(p+'transition') is not None
            or slide.find(p+'extLst') is not None):
        raise ValueError('Use only with static, newly generated slides without transitions or extension lists')
    all_shapes = list(slide.iter(p+'cNvPr'))
    ids = Counter(node.get('id') for node in all_shapes)
    targets = []
    if len(names) != len(set(names)):
        raise ValueError('Select a layout group once')
    for name in names:
        matches = [el for el in tree if el.tag == p+'grpSp' and
                   el.find(p+'nvGrpSpPr/'+p+'cNvPr') is not None and
                   el.find(p+'nvGrpSpPr/'+p+'cNvPr').get('name') == name]
        if len(matches) != 1 or sum(n.get('name') == name for n in all_shapes) != 1:
            raise ValueError(f'{name}: expected one directly named exported group')
        group = matches[0]
        if not plain_wrapper(group):
            raise ValueError(f'{name}: keep this transformed, decorated or nontrivial group intact')
        key = group[0][0].get('id')
        if (not key or ids[key] != 1 or any(el.get('spid') == key or
                (el.tag in (a+'stCxn',a+'endCxn') and el.get('id') == key) for el in slide.iter())):
            raise ValueError(f'{name}: cannot remove a referenced or ambiguous group identity')
        targets.append(group)
    for g in targets:
        i = list(tree).index(g)
        children = list(g)[2:]
        tree.remove(g)
        for j, child in enumerate(children):
            tree.insert(i+j,child)

def expose_children(generated, selected):
    """Run only on the converter's temporary output, before native verification."""
    if not selected:
        return
    from lxml import etree
    tmp = None
    try:
        with ZipFile(generated) as package:
            parts = ordered_slides(package)
            patches = {}
            for page, names in selected.items():
                if type(page) is not int or not 1 <= page <= len(parts):
                    raise ValueError('Unknown export page for editable groups')
                part = parts[page-1]
                root = etree.fromstring(package.read(part), etree.XMLParser(resolve_entities=False, no_network=True))
                separate(root,names)
                patches[part] = etree.tostring(root, encoding='UTF-8', xml_declaration=True, standalone=True)
            with NamedTemporaryFile(dir=Path(generated).parent, suffix='.pptx', delete=False) as handle:
                tmp = Path(handle.name)
                with ZipFile(handle, 'w') as dest:
                    dest.comment = package.comment
                    for part in package.infolist():
                        payload = patches[part.filename] if part.filename in patches else package.read(part)
                        dest.writestr(part, payload)
        tmp.replace(generated)
    finally:
        if tmp is not None and tmp.is_file():
            tmp.unlink()
