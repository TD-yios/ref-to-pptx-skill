"""Count independently useful, visible information per slide at outline and projection review."""
import re
import unicodedata
from production_policy import recorded, without_list_label


ORDINARY_MINIMUM = 4
PROTOCOL = 'on-screen-facts-v1'


def words(value):
    return value.strip() if isinstance(value, str) and any(c.isalnum() for c in value) else ''


def compact(value):
    return ''.join(words(value).split()).casefold()


def fact_key(value):
    plain = words(without_list_label(words(value)))
    return re.sub(r'[\s，,。；;：:！？!?]+', '', unicodedata.normalize('NFKC', plain).casefold()).strip('.')


def recorded_fact(value):
    return recorded(without_list_label(words(value)))


def primary_reference(slide):
    use = slide.get('reference_use', {})
    refs = use.get('pages', [])
    if not refs or use.get('mode') not in ('direct', 'adapt'):
        return None
    if use['mode'] == 'adapt' and use.get('scope') == 'accent' and recorded(use.get('scope_basis')):
        return None
    return refs[0]


def reference_signature(slide, rubric):
    ref = primary_reference(slide)
    if not ref:
        return None
    item = rubric.get('information_references', {}).get(ref, {})
    entry = item.get('entry') if isinstance(item, dict) else None
    route = item.get('route') if isinstance(item, dict) else None
    if not recorded(entry) or not recorded(route) or fact_key(entry) == fact_key(route):
        raise ValueError(f'{ref}: identify the original whole-page entry and reading route independently')
    return (fact_key(entry), fact_key(route))


def evidence_on_slide(slide, refs):
    page = slide['id']
    if not isinstance(refs, list) or not refs:
        raise ValueError(f'{page}: locate each answer in the proposed copy or visual')
    for ref in refs:
        if not isinstance(ref, dict) or len(ref) != 1:
            raise ValueError(f'{page}: each evidence locator uses one copy or visual index')
        kind, index = next(iter(ref.items()))
        field = {'copy': 'content', 'visual': 'visuals'}.get(kind)
        if field is None or type(index) is not int or not 1 <= index <= len(slide.get(field, [])):
            raise ValueError(f'{page}: the evidence must exist on this slide (1-based copy/visual index)')
    if all('copy' in r and compact(slide['content'][r['copy']-1]) == compact(slide['title']) for r in refs):
        raise ValueError(f'{page}: a title alone does not support the answer')


def planned_facts(slide):
    facts = []
    for point in slide['reading']:
        details = point.get('details', [point])
        if not isinstance(details, list) or not details:
            raise ValueError(f"{slide['id']}: list the distinct on-screen facts that answer the question")
        for item in details:
            if not isinstance(item, dict) or not recorded_fact(item.get('answer')):
                raise ValueError(f"{slide['id']}: each detail needs an answer and its on-slide evidence")
            evidence_on_slide(slide, item.get('evidence'))
            facts.append(fact_key(item['answer']))
    return facts


def thresholds(plan, pages, rubric, originals):
    references = rubric.get('information_references', {})
    exceptions = rubric.get('single_result', {})
    if not isinstance(references, dict) or not isinstance(exceptions, dict):
        raise ValueError('Use objects for information_references and single_result in the frozen rubric')
    slides = {s['id']: s for s in pages.values()}
    if exceptions.keys() - slides.keys():
        raise ValueError('A single_result exception must refer to an actual information page')
    requirements = {r['id']: r for r in plan.get('requirements', [])}
    result = {}
    for page, slide in slides.items():
        minimum = ORDINARY_MINIMUM
        use = slide.get('reference_use', {})
        refs = use.get('pages', []) if use.get('mode') in ('direct', 'adapt') else []
        # The same source may be used on two slides, once for its complete layout
        # and once just for a rule/colour. Capacity belongs to the former use only.
        if use.get('mode') == 'adapt' and use.get('scope') == 'accent' and recorded(use.get('scope_basis')):
            refs = []
        for ref in refs:
            entry = references.get(ref)
            if not isinstance(entry, dict):
                raise ValueError(f'{page}: assess reference {ref} for information capacity in the independent rubric')
            fields = entry.keys() - {'entry', 'route'}
            if fields == {'visual_only'} and recorded(entry['visual_only']):
                continue
            items = entry.get('facts')
            if fields != {'facts'} or not isinstance(items, list) or not items:
                raise ValueError(f'{ref}: give the original page facts or explain its purely visual use')
            keys = {fact_key(f) for f in items}
            if '' in keys or len(keys) != len(items) or not all(recorded_fact(f) for f in items):
                raise ValueError(f'{ref}: count each distinct reference fact once')
            minimum = max(minimum, len(items))
        reference_signature(slide, rubric)
        if page in exceptions:
            item = exceptions[page]
            req = requirements.get(item.get('requirement')) if isinstance(item, dict) and isinstance(item.get('requirement'), str) else None
            original = originals.get(req['id'], {}) if req else {}
            narrow = original.get('single_result', {})
            if (not req or req.get('origin') != 'user' or req.get('scope') != 'pages'
                    or req['id'] not in slide.get('requirements', []) or not words(item.get('quote'))
                    or compact(item['quote']) != compact(req.get('text'))
                    or req.get('delivery', {}).get('page') != page or original.get('where') not in ('screen','either')
                    or not original.get('source') or req.get('source') != original['source']
                    or not isinstance(narrow, dict) or not words(narrow.get('outcome'))
                    or compact(narrow.get('quote')) != compact(item['quote'])
                    or compact(narrow['outcome']) not in compact(item['quote'])):
                raise ValueError(f'{page}: a single-result page needs the exact user instruction and the outcome classified by the original-only reviewer')
            minimum = 1
        result[page] = minimum
    return result


def review_plan(plan, pages, report, rubric, *, base=None):
    """The author's candidates and the independent reviewer's credits are separate inputs."""
    from production_review import load_originals
    originals = load_originals(plan, base) if rubric.get('single_result') and base is not None else {}
    limits = thresholds(plan, pages, rubric, originals)
    credit = report.get('information_credit', {})
    if not isinstance(credit, dict) or credit.keys() != limits.keys():
        raise ValueError('The independent page-plan report needs information_credit for every information page')
    for slide in pages.values():
        page = slide['id']
        facts = planned_facts(slide)
        ids = credit[page]
        if (not isinstance(ids, list) or any(type(i) is not int or not 1 <= i <= len(facts) for i in ids)
                or len({facts[i-1] for i in ids}) != len(ids)):
            raise ValueError(f'{page}: credit distinct, in-range on-screen facts once each')
        if len(ids) < limits[page]:
            raise ValueError(f'{page}: {len(ids)} distinct facts credited, {limits[page]} required; revisit the research or merge the page')
    return limits


def observed_facts(note, row, readback):
    facts = note.get('facts')
    if not isinstance(facts, list) or len(facts) < row['minimum_facts']:
        return False
    # A long title cannot supply several pieces of proof through shorter quotes from it.
    body = [t for t in row['text'] if compact(t) != compact(row['title'])]
    seen, anchors = set(), set()
    for fact in facts:
        if not isinstance(fact, dict) or not readback(fact, row['title'], body):
            return False
        answer = fact_key(fact['answer'])
        anchor = fact['anchor']
        # Different parts or properties of one graph can each carry a finding.
        if 'quote' in anchor:
            location = ('quote', fact_key(anchor['quote']))
        else:
            location = ('visual', fact_key(anchor['detail']))
        if not answer or not recorded_fact(fact['answer']) or answer in seen or location in anchors:
            return False
        seen.add(answer)
        anchors.add(location)
    return True
