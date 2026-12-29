"""Keep distinct image roles on one slide from being silently interchanged."""
from hashlib import sha256


IMAGE = '{http://www.w3.org/2000/svg}image'
KEY = 'data-ref-asset'


def role_map(slide, svg, prefix=''):
    """Return explicit slot → asset pairs, or an unambiguous one-to-one ID convention.

    Multiple uses of one image are fine. A single accidental ID match on a legacy
    page carries no meaning. Never guess based on order, image size or filename.
    """
    images = list(svg.iter(IMAGE))
    expected = {v['asset'] for v in slide.get('visuals', []) if v.get('kind')=='raster'}
    slots = [img.get('id','').removeprefix(prefix) for img in images]
    if not any(KEY in img.attrib for img in images):
        if len(expected)>1 and len(slots)==len(expected) and set(slots)==expected:
            return {s:s for s in slots}
        return {}
    result = {}
    for slot,img in zip(slots,images):
        if KEY not in img.attrib:
            continue
        asset = img.get(KEY)
        if not slot or slots.count(slot)!=1 or asset not in expected:
            raise ValueError(f"{slide['id']}: each {KEY} needs a unique image id and a planned visual asset on this page")
        result[slot]=asset
    return result


def check_roles(slide, svg, assets, source_dir, *, prefix='', frozen=None, initialize=False):
    """Respect any supplied digest. Only explicit author bindings can fill a missing one."""
    roles = role_map(slide, svg, prefix)
    page = slide['id']
    if frozen is not None and any(roles.get(k)!=v for k,v in frozen.items()):
        raise ValueError(f'{page}: a registered picture role changed. Restore the image ids or rebuild from the revised plan.')
    for image in svg.iter(IMAGE):
        slot = image.get('id','').removeprefix(prefix)
        if slot not in roles:
            continue
        ident = roles[slot]
        asset = assets[ident]
        href = image.get('href') or image.get('{http://www.w3.org/1999/xlink}href','')
        if not href or href.startswith(('//','\\\\')) or '://' in href or href.startswith('data:'):
            raise ValueError(f'{page}/{slot}: use a local raster file for the SVG')
        source = (source_dir/href).resolve()
        if not initialize and not source.is_relative_to(source_dir.resolve().parent.parent):
            raise ValueError(f'{page}/{slot}: image points outside this project')
        if source.suffix.lower() not in {'.png','.jpg','.jpeg','.webp'} or not source.is_file():
            raise ValueError(f'{page}/{slot}: expected an existing raster file for {ident}')
        actual = sha256(source.read_bytes()).hexdigest()
        if not asset.get('sha256') and initialize and image.get(KEY)==ident:
            asset['sha256'] = actual
        elif not asset.get('sha256'):
            raise ValueError(f'{page}/{slot}: set the planned hash for {ident} or identify its image with {KEY} when initializing.')
        elif actual!=asset.get('sha256'):
            raise ValueError(f'{page}/{slot}: picture differs from planned asset {ident}. '
                             'Verify the source and placement. Only revise the asset hash for an intentional replacement.')
    return roles


def prepare(plan, prepared):
    """Check bindings before writing the project and its reports. Do not alter the authoring file."""
    by_id = {a['id']:a for a in plan.get('assets',[])}
    result = {}
    for slide,(_,page,source,svg) in zip(plan['slides'],prepared,strict=True):
        if page!=slide['id']:
            raise ValueError('Cannot bind image assets across a changed page order')
        roles = check_roles(slide,svg,by_id,source.parent,initialize=True)
        if roles:
            result[page]=roles
    for slide in plan['slides']:
        for v in slide['visuals']:
            if v.get('kind')=='raster' and not by_id[v['asset']].get('sha256'):
                raise ValueError(f"{slide['id']}: record assets[{v['asset']}].sha256 for the actual picture "
                                 f"or identify its image with id and {KEY} before initializing the project.")
    return result
