"""Checks shared by original intake, research review and export."""
import json
import math
import re

from production_policy import independent_reviewer, recorded, without_list_label
from protected_copy import check_page_order, check_route, check_source, record_page_order
from reference_fidelity import checked_bytes, reference_file, require_region, unique_object


def text(value, label):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f'{label} needs a concrete observation or locator')
    return value.strip()


def object_at(value, label):
    if not isinstance(value, dict):
        raise ValueError(f'{label} needs a keyed object')
    return value


def original_needed(plan):
    preparation = plan.get('content_intake', {}).get('basis', {}).get('preparation') or {}
    return (plan.get('brief', {}).get('input_mode') == 'user_outline'
            or any(s.get('kind') == 'supplied' for s in plan.get('sources', []))
            or preparation.get('mode') == 'substantial'
            or bool(plan.get('content_intake', {}).get('original_inventory')))


def load_originals(plan, base):
    """Original-only reviewer receipt. A topic, an optional file and a required outline differ."""
    if not original_needed(plan):
        return {}
    intake = object_at(plan.get('content_intake', {}), 'content_intake')
    if not intake.get('original_inventory'):
        raise ValueError('Missing content_intake.original_inventory. Have an independent reader '
                         'inventory the original materials before outlining. See references/content-intake.md.')
    binding = object_at(intake.get('original_inventory'), 'content_intake.original_inventory')
    path = reference_file(base, binding.get('file'), 'original_inventory.file')
    raw = checked_bytes(path, binding.get('sha256'), 'original inventory')
    report = json.loads(raw.decode('utf-8-sig'), object_pairs_hook=unique_object)
    if not independent_reviewer(report.get('reviewer'), intake.get('author')):
        raise ValueError('The original-only inventory needs a reviewer independent of the author')
    preparation = intake.get('basis', {}).get('preparation') or {}
    if preparation.get('mode') == 'substantial':
        expected = object_at(report.get('questions'), 'original-only research questions')
        planned = object_at(preparation.get('questions'), 'research questions')
        if not expected or expected.keys() != planned.keys():
            raise ValueError('Research questions differ from the independent reading of the original brief')
        for key, question in expected.items():
            if text(question, key) != object_at(planned[key], key).get('question'):
                raise ValueError(f'{key}: retain the original question when reviewing candidate evidence')
    sources = object_at(report.get('sources'), 'original inventory sources')
    supplied = {s['id'] for s in plan.get('sources', []) if s.get('kind') == 'supplied'}
    if sources.keys() != supplied:
        raise ValueError('Classify each supplied original in the independent inventory, including optional and visual materials')
    result = {}
    for source, entry in sources.items():
        object_at(entry, source)
        role = entry.get('role')
        if role not in ('required', 'optional', 'visual'):
            raise ValueError(f'{source} needs its actual use: required, optional or visual')
        text(entry.get('basis'), source + '.basis')
        original = reference_file(base, entry.get('file'), source + '.file')
        source_bytes = checked_bytes(original, entry.get('sha256'), source + ' original')
        items = object_at(entry.get('items', {}), source + '.items')
        if bool(items) != (role == 'required'):
            raise ValueError(f'{source}: enumerate required topics only for a required original')
        for ident, item in items.items():
            object_at(item, ident)
            if ident in result or item.get('where') not in ('screen', 'notes', 'either'):
                raise ValueError(f'{ident} needs a unique ID and required delivery channel')
            text(item.get('text'), ident + '.text')
            text(item.get('locator'), ident + '.locator')
            result[ident] = {**item, 'source': source}
        check_source(items, original, source_bytes)
        record_page_order(source, entry, result)
    if plan['brief'].get('input_mode') == 'user_outline' and not result:
        raise ValueError('Register the supplied outline, including a saved chat excerpt, and its required topics')
    if 'pilot_parent' in intake:
        parent_ref = object_at(intake['pilot_parent'], 'single-page pilot parent')
        path = reference_file(base, parent_ref.get('file'), 'full plan for this pilot')
        raw = checked_bytes(path, parent_ref.get('sha256'), 'approved full plan for this pilot')
        parent = json.loads(raw.decode('utf-8-sig'), object_pairs_hook=unique_object)
        if ('pilot_parent' in parent.get('content_intake', {}) or len(plan['slides']) != 1
                or len(parent['slides']) <= 1 or binding['sha256'] != parent['content_intake']['original_inventory']['sha256']):
            raise ValueError('A pilot must derive from the complete plan and the same original inventory')
        page = plan['slides'][0]['id']
        if page not in parent['brief'].get('pilot_pages', []):
            raise ValueError('Pilot source coverage must use a representative approved in the full plan')
        from review_archive import DIRECTORY, require_content
        require_content(path.parent / DIRECTORY, parent, 'page-plan', calibrated=True)
        plan_coverage(parent, result)
        selected = {req['id']: req for req in parent.get('requirements', []) if req.get('delivery', {}).get('page') == page}
        if any(selected.get(req['id']) != req for req in plan.get('requirements', []) if 'source' in req):
            raise ValueError('Pilot delivery differs from the approved full-plan requirement')
        return {key: result[key] for key in selected}
    return result


def plan_coverage(plan, originals):
    requirements = {r['id']: r for r in plan.get('requirements', []) if 'source' in r}
    if requirements.keys() != originals.keys():
        delta = originals.keys() ^ requirements.keys()
        raise ValueError('Page requirements differ from the original-only inventory: ' + ', '.join(sorted(delta)))
    for ident, original in originals.items():
        req = requirements[ident]
        if (req.get('source') != original['source'] or req.get('locator') != original['locator']
                or req.get('origin') != 'user' or req.get('scope') != 'pages'):
            raise ValueError(f'{ident} must map to its actual required source and locator')
        delivery = object_at(req.get('delivery'), ident + '.delivery')
        check_route(ident, original, delivery)
        page = next((s for s in plan['slides'] if s['id'] == delivery.get('page')), None)
        if page is None or ident not in page.get('requirements', []):
            raise ValueError(f'{ident} needs the actual planned delivery page')
        where = delivery.get('where')
        if where not in ('screen', 'notes') or original['where'] not in ('either', where):
            raise ValueError(f'{ident} must appear in the channel required by the original: {original["where"]}')
        if 'visual' in delivery:
            if where != 'screen':
                raise ValueError(f'{ident}: a visual must be shown on the slide')
            text(delivery['visual'], ident + '.delivery.visual')
            require_region(delivery.get('region'), ident + '.delivery.region')
        else:
            text(delivery.get('quote'), ident + '.delivery.quote')
    if originals:
        check_page_order(plan, originals, requirements)


def matches_original(a, b):
    """JSON equality for score sheets. 1 and 1.0 agree, but True isn't a weight."""
    if type(a) in (int, float) and type(b) in (int, float):
        return a == b
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(matches_original(v, b[k]) for k, v in a.items())
    if isinstance(a, list):
        return len(a) == len(b) and all(matches_original(x, y) for x, y in zip(a, b))
    return a == b


def scored_evidence(review, raw, *, artifact=None, inventory=None, stage=None, version=None):
    """Bind the maker's metadata to the independent, unchanged original score sheet."""
    original = object_at(json.loads(raw.decode('utf-8-sig'), object_pairs_hook=unique_object), 'original grade')
    if stage and 'stage' in original and original['stage'] != stage:
        raise ValueError(f'{stage}: independent report identifies a different review stage')
    if version is not None:
        for key in ('workflow_sha256', 'fidelity_sha256'):
            if key in original and key in version and original[key] != version[key]:
                raise ValueError(f'{stage}: independent report has a different {key}')
    for key in ('reviewer', 'minimum', 'score', 'items', 'issues'):
        if key not in original or not matches_original(original[key], review.get(key)):
            raise ValueError('Independent receipt and recorded grade differ at ' + key)
    fingerprints = [original[k] for k in ('artifact_sha256', 'draft_sha256') if k in original]
    if artifact is not None and (not fingerprints or any(value != artifact for value in fingerprints)):
        raise ValueError('The reviewer must identify the exact version inspected')
    if inventory is not None and original.get('original_inventory_sha256') != inventory:
        raise ValueError('The reviewer must use the frozen original-only inventory')
    if not isinstance(review.get('rubric'), dict) or original.get('rubric_sha256') != review['rubric'].get('sha256'):
        raise ValueError('The independent grade must name the rubric frozen before the candidate')
    seen = set()
    for row in original['items']:
        ident = row['id']
        if not recorded(row.get('evidence')):
            raise ValueError(f'{ident}: replace incomplete evidence with what the reviewer observed')
        if row.get('critical'):
            text(row.get('locator'), ident + '.locator')
            test = text(row.get('test'), ident + '.test')
            observed = text(row.get('evidence'), ident + '.evidence')
            if not recorded(test) or not recorded(row.get('locator')):
                raise ValueError(f'{ident}: finish the test and locate it on the reviewed artifact')
            pair = tuple(' '.join(s.casefold().split()) for s in (test, observed))
            if pair in seen:
                raise ValueError(f'{ident}: a different critical item repeats the same test and observation')
            seen.add(pair)
        if row.get('score', 0) > 4 and not recorded(row.get('countercheck')):
            raise ValueError(f'{ident}: replace the incomplete countercheck')


def frozen_rubric(review, stage, base):
    """Reject silently changed weights, omitted critical items and shifted pass lines."""
    ref = object_at(review.get('rubric'), stage + '.rubric')
    raw = checked_bytes(reference_file(base, ref.get('file'), 'original scoring rubric'), ref.get('sha256'), 'scoring rubric')
    rubric = json.loads(raw.decode('utf-8-sig'), object_pairs_hook=unique_object)
    if rubric.get('reviewer') != review.get('reviewer') or rubric.get('stage') != stage:
        raise ValueError(f'{stage}: use the criteria established by this stage reviewer')
    expected = object_at(rubric.get('items'), stage + ' frozen rubric.items')
    actual = {row['id']: row for row in review['items']}
    if expected.keys() != actual.keys() or not matches_original(rubric.get('minimum'), review.get('minimum')):
        raise ValueError(f'{stage}: scored items and minimum must match the frozen rubric')
    for ident, row in expected.items():
        object_at(row, ident)
        text(row.get('criterion'), ident + '.criterion')
        if not recorded(row['criterion']):
            raise ValueError(f'{stage}: unfinished criterion for {ident}')
        if any(not matches_original(row.get(k, False), actual[ident].get(k, False)) for k in ('critical', 'weight')):
            raise ValueError(f'{stage}: weight or critical status changed for {ident}')
    return raw.decode('utf-8')


def effective_prose(article, unit, *, originals=()):
    """Conservative mechanical first pass. A reviewer still checks paraphrase, relevance and evidence."""
    def normalized(sentence):
        # Punctuation in a list is cheap to vary. Signs and decimal points in
        # quantities can change what was observed.
        folded = sentence.casefold().replace('−','-').replace('．','.')
        return ''.join(re.findall(r'\w+|(?<=\d)[.:](?=\d)|[+-](?=\s*\d)|[<>=≤≥±≈‰%/×]', folded))

    def sentences(raw):
        fenced = None
        for line in raw.splitlines():
            line = line.strip()
            fence = re.match(r'^(`{3,}|~{3,})', line)
            if fence:
                if not fenced:
                    fenced = fence[1]
                elif fence[1].startswith(fenced):
                    fenced = None
                continue
            if fenced or not line or line.startswith(('#', '>', '|', '![', '[^')):
                continue
            line = re.sub(r'!?\[([^\]]*)\]\([^)]*\)', r'\1', line)
            line = re.sub(r'https?://\S+|“[^”]*”|「[^」]*」|"[^"]*"|`[^`]*`', '', line)
            yield from re.split(r'[。！？!?；;]|(?<=\w)\.(?=\s|$)', without_list_label(line))

    seen = {normalized(s) for original in originals for s in sentences(original)}
    count = 0
    for sentence in sentences(article):
        key = normalized(sentence)
        if not key or key in seen:
            continue
        seen.add(key)
        if unit == 'han':
            count += len(re.findall(r'[\u3400-\u9fff]', sentence))
        else:
            count += len(re.findall(r"[^\W\d_]+(?:['’-][^\W\d_]+)*", sentence, re.UNICODE))
    return count


def check_research(plan, base):
    intake = plan['content_intake']
    basis = intake.get('basis', {})
    if basis.get('kind') != 'research':
        return
    depth = object_at(basis.get('preparation'), 'research preparation')
    review = intake.get('research_review', {})
    critical = {row['id'] for row in review.get('items', []) if row.get('critical') and row.get('score', 0) >= 4}
    questions = object_at(depth.get('questions'), 'research preparation.questions')
    if not questions:
        raise ValueError('Research needs evidence and a choice for the actual core questions')
    for ident, item in questions.items():
        object_at(item, ident)
        if item.get('section') not in basis.get('sections', {}):
            raise ValueError(f'{ident}: locate the question in an actual research section')
        for field in ('question', 'evidence', 'alternative_or_limit', 'choice'):
            if not recorded(item.get(field)):
                raise ValueError(f'{ident}.{field}: supply the actual research observation')
        if item['evidence'].strip() == item['alternative_or_limit'].strip():
            raise ValueError(f'{ident}: repeated evidence is not another candidate or a source limitation')
        if 'research-question:' + ident not in critical:
            raise ValueError(f'Independently verify the evidence and choice for research-question:{ident}')
    mode = depth.get('mode')
    text(depth.get('basis'), 'scope and basis for the research estimate')
    if mode == 'focused':
        if 'research-scope' not in critical:
            raise ValueError('Have the reviewer verify the focused scope against the brief')
        return
    if mode != 'substantial':
        raise ValueError('Research preparation mode must be substantial or focused')
    spoken = depth.get('spoken_length')
    adoption = depth.get('adoption', 0.2)
    unit = depth.get('unit')
    if (unit not in ('han', 'words') or type(spoken) is not int or spoken <= 0
            or type(adoption) not in (int, float) or not 0 < adoption <= 1):
        raise ValueError('Set a positive spoken_length, comparable unit (han/words) and adoption fraction')
    article = checked_bytes(reference_file(base, basis['file'], 'research article'), basis['sha256'], 'research article')
    copied = []
    for source in depth.get('verbatim_files', []):
        copied.append(reference_file(base, source, 'verbatim source').read_text(encoding='utf-8-sig'))
    candidate = effective_prose(article.decode('utf-8-sig'), unit, originals=copied)
    target = math.ceil(spoken / adoption)
    if 'research-scope' not in critical:
        raise ValueError('Independently verify research scope, selection ratio and usable material')
    if candidate < target:
        if not recorded(depth.get('exception')):
            raise ValueError(f'{candidate}/{target} usable {unit}, explain the evidence for a shorter research draft')
        if 'research-exception' not in critical:
            raise ValueError('Below the preparation estimate: independently verify the specific source or visual exception')
    return candidate, target
