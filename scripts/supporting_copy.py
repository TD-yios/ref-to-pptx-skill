"""Read supporting text on actual slides, independently of figure/fact and font checks."""
import hashlib
from pathlib import Path
import xml.etree.ElementTree as ET

from information_density import compact, fact_key, primary_reference, words
from production_policy import recorded
from project_state import Q, checked, read, sha


def groups(value, label):
    if (not isinstance(value, dict) or not value or
            any(not words(key) or not recorded(job) for key, job in value.items()) or
            len({fact_key(job) for job in value.values()}) != len(value)):
        raise ValueError(f'{label}: describe the distinct jobs of the explanatory text groups')
    return value


def nested_passage(quotes, paragraphs):
    """Find a passage that only repeats part of another credited text group.

    Keep adjacent explanations and shared wording. The same short phrase can
    also occur elsewhere on the screen. Its length alone says little.
    """
    for name, part in quotes.items():
        containers = [q for q in quotes.values() if len(q) > len(part) and part in q]
        if not containers or not part:
            continue
        independent = False
        for paragraph in paragraphs:
            pos = paragraph.find(part)
            while pos >= 0:
                # Only a longer occurrence that encloses this exact span matters.
                if not any(paragraph.find(q, max(0, pos + len(part) - len(q)), pos + len(q)) >= 0
                           for q in containers):
                    independent = True
                    break
                pos = paragraph.find(part, pos + 1)
            if independent:
                break
        if not independent:
            return name
    return None


def planned(pages, rubric):
    """The original-only reviewer sets each group's job, or identifies a figure-led page."""
    criteria = rubric.get('supporting_copy', {})
    if not isinstance(criteria, dict):
        raise ValueError('supporting_copy in the independent rubric must be an object')
    result = {}
    for page, slide in pages.items():
        ident = slide['id']
        ref = primary_reference(slide)
        rule = criteria.get('page:' + ident)
        if rule is None and ref:
            rule = criteria.get('ref:' + ref)
        if not isinstance(rule, dict) or not recorded(rule.get('basis')):
            raise ValueError(f'{ident}: describe the observed reference or audience task in supporting_copy (content-intake.md)')
        if set(rule) == {'basis', 'figure_led'} and recorded(rule['figure_led']):
            if fact_key(rule['basis']) == fact_key(rule['figure_led']):
                raise ValueError(f'{ident}: identify what the audience can actually read from the figure')
            continue
        if set(rule) != {'basis', 'groups'}:
            raise ValueError(f'{ident}: supply explanatory groups or identify the figure and how it carries the answer')
        result[page] = {'basis': rule['basis'], 'jobs': groups(rule['groups'], ident)}
    return result


def review_outline(pages, rubric, verdict):
    rules = planned(pages, rubric)
    credits = verdict.get('supporting_copy_credit', {})
    ids = {pages[number]['id'] for number in rules}
    if not isinstance(credits, dict) or credits.keys() != ids:
        raise ValueError('Give supporting_copy_credit for each page with explanatory text groups')
    for number, rule in rules.items():
        slide = pages[number]
        ident = slide['id']
        credited = credits[ident]
        if not isinstance(credited, dict) or credited.keys() != rule['jobs'].keys():
            raise ValueError(f'{ident}: locate the explanatory passage for each declared group in the actual outline')
        material = slide.get('content', [])
        used = set()
        by_index = {}
        rule['outline_copy'] = {}
        for name, item in credited.items():
            index = item.get('copy') if isinstance(item, dict) else None
            quote = compact(item.get('quote')) if isinstance(item, dict) else ''
            if (type(index) is not int or not 1 <= index <= len(material) or not quote or
                    quote not in compact(material[index - 1]) or quote in compact(slide['title']) or
                    quote == compact(name) or fact_key(quote) in used):
                raise ValueError(f'{ident}/{name}: credit distinct, explanatory on-slide copy from the page outline')
            used.add(fact_key(quote))
            rule['outline_copy'][name] = item['quote']
            by_index.setdefault(index, {})[name] = quote
        for index, passages in by_index.items():
            duplicate = nested_passage(passages, [compact(material[index-1])])
            if duplicate is not None:
                raise ValueError(f'{ident}/{duplicate}: copy {index} reuses part of another credited passage. '
                                 'Locate the separate explanation or review the required groups.')
    return rules


def register(root, file):
    """Declare a local copy repair, including on an already built deck without a plan."""
    from revise_project import atomic_write, json_bytes
    from project_state import verify_manifest
    build = verify_manifest(root)
    data = read(file)
    roster = {slide['id'] for slide in build['pages']}
    if not isinstance(data, dict) or not isinstance(data.get('pages'), dict) or not data['pages']:
        raise ValueError('Declare the slide author and the affected page IDs')
    author = words(data.get('author'))
    existing = build.get('supporting_copy_scope', {})
    plan_path = root / 'project/plan.json'
    author_on_plan = read(plan_path).get('content_intake', {}).get('author') if plan_path.is_file() else None
    if not author or any(name != author for name in (existing.get('author'), author_on_plan) if name):
        raise ValueError('Use the actual slide author for independent review')
    pages = dict(existing.get('pages', {}))
    copies = {}
    for ident, item in data['pages'].items():
        if ident not in roster or not isinstance(item, dict) or not recorded(item.get('basis')):
            raise ValueError(f'{ident}: use an actual slide ID and identify its reference or audience task')
        jobs = groups(item.get('groups'), ident)
        rule = {'basis': item['basis'], 'jobs': jobs}
        if item.get('reference'):
            original = (file.parent / item['reference']).resolve()
            if original.suffix.lower() not in {'.png', '.jpg', '.jpeg', '.webp'} or not original.is_file():
                raise ValueError(f'{ident}: use the actual reference-page image or the relevant crop')
            raw = original.read_bytes()
            name = hashlib.sha256(raw).hexdigest()
            target = f'review-history/copy-references/{name}{original.suffix.lower()}'
            copies[target] = raw
            rule.update(reference=target, reference_sha256=name)
        pages[ident] = rule
    scope = {'author': author, 'pages': pages}
    for target, raw in copies.items():
        path = checked(root, target)
        if not path.exists() or sha(path) != Path(target).stem:
            path.parent.mkdir(parents=True, exist_ok=True)
            atomic_write(path, raw)
    if scope != existing:
        for name in ('delivery-report.json', 'preview-delivery-report.json'):
            if (root / name).is_file():
                atomic_write(root / name, json_bytes({'status': 'pending', 'reason': 'Supporting text needs a new independent review', 'pages': list(pages)}))
        build['supporting_copy_scope'] = scope
        atomic_write(root / 'build.json', json_bytes(build))
    return list(pages)


def attach(root, stage, build, rows, rules):
    from reading_review import AUTHOR, CHECKS, native_paragraphs
    scope = build.get('supporting_copy_scope', {})
    local = scope.get('pages', {})
    roster = {s['id'] for s in build['pages']}
    if local.keys() - roster:
        raise ValueError('A page declared for supporting-copy review is missing from this build')
    native = None
    for slide in build['pages']:
        page, ident = str(slide['page']), slide['id']
        declarations = []
        if page in rules:
            declarations.append(('supporting-copy', rules[page]))
        if ident in local:
            declarations.append(('supporting-copy-revision', local[ident]))
        if not declarations:
            continue
        row = rows[page]
        checks = row.setdefault(CHECKS, {})
        if ident in local:
            if row.get(AUTHOR) and row[AUTHOR] != scope['author']:
                raise ValueError(f'{ident}: the repair must identify the original slide author for independent review')
            row[AUTHOR] = scope['author']
        visible = checks.get('information', {}).get('text')
        if visible is None and stage == 'ppt':
            if native is None:
                native = native_paragraphs(read(root / 'export-manifest.json')['pptx'])
            visible = native[page]
        if visible is None:
            svg = ET.parse(checked(root, slide['svg'])).getroot()
            visible = [''.join(el.itertext()) for el in svg.iter(Q+'text')]
        for key, rule in declarations:
            evidence = {**rule, 'title': checks.get('information', {}).get('title') or slide.get('name', ident), 'text': visible}
            if 'reference' in rule:
                ref = checked(root, rule['reference'])
                if sha(ref) != rule['reference_sha256']:
                    raise ValueError(f'{ident}: the declared supporting-copy reference has changed')
                evidence['reference_image'] = str(ref)
            elif checks.get('visual', {}).get('reference_image'):
                evidence['reference_image'] = checks['visual']['reference_image']
            checks[key] = evidence


def observed(note, row):
    if note['status'] != 'passed':
        return True
    readback = note.get('readback')
    if (not isinstance(readback, dict) or not readback or readback.keys() != row['jobs'].keys()
            or not all(recorded(job) for job in row['jobs'].values())):
        return False
    comparison, hierarchy = fact_key(note.get('comparison')), fact_key(note.get('hierarchy'))
    if not all(recorded(note.get(key)) for key in ('comparison','hierarchy')):
        return False
    if not comparison or not hierarchy or hierarchy == comparison:
        return False
    anchors, additions = set(), set()
    for name, item in readback.items():
        if not isinstance(item, dict) or not words(item.get('where')) or not all(
                recorded(item.get(key)) for key in ('where', 'adds')):
            return False
        quote, addition = fact_key(item.get('quote')), fact_key(item.get('adds'))
        if (not quote or not addition or quote in fact_key(row['title']) or quote == fact_key(name) or
                addition in {fact_key(name), fact_key(item['where'])} or
                quote in anchors or addition in additions or
                not any(compact(item['quote']) in compact(paragraph) for paragraph in row['text'])):
            return False
        if 'outline_copy' in row:
            approved = compact(row['outline_copy'][name])
            seen = compact(item['quote'])
            if seen not in approved and approved not in seen and not recorded(item.get('rewritten')):
                return False
        anchors.add(quote)
        additions.add(addition)
    passages = {name: compact(item['quote']) for name, item in readback.items()}
    return nested_passage(passages, [compact(p) for p in row['text']]) is None
