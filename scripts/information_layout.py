"""Blind, whole-page composition review for information pages borrowing a source layout."""
import json
import hashlib

from information_density import fact_key, primary_reference as primary, reference_signature as signature, words
from production_policy import independent_reviewer
from project_state import digest
from reference_fidelity import checked_bytes, reference_file, require_region, source_report, unique_object


def layout_rows(slides, sources, rubric):
    """Equivalent original layouts share a correct answer; colours or file names need not be guessed."""
    originals = {}
    for slide in slides:
        ref = primary(slide)
        if ref:
            originals[ref] = signature(slide, rubric)
    by_hash = {}
    for ref in originals:
        src = sources[ref]
        by_hash[src['sha256']] = src['image']
    options = {'R' + str(i): {'sha256': h, 'image': by_hash[h]} for i, h in enumerate(sorted(by_hash), 1)}
    rows = {}
    for ref, form in originals.items():
        acceptable = {sources[r]['sha256'] for r in originals if originals[r] == form}
        rows[ref] = {'options': options, 'accepted_choices': [key for key, value in options.items()
                     if value['sha256'] in acceptable], 'source_structure': list(form)}
    return rows


def add_layout_rows(base, plan, frozen, pages, proof, rubric, checks):
    if not any(primary(slide) for slide in pages.values()):
        return
    if base is None:
        raise ValueError('Whole-page information references require the independently reviewed original images')
    sources = {}
    slides = list(pages.values())
    for entries in frozen.values():
        for item in entries.values():
            sources[item['reference']] = {'sha256': item['original_sha256'], 'image': str(base / item['original'])}
    parent = plan.get('content_intake', {}).get('pilot_parent')
    if parent:
        from reading_review import information_pages
        from review_archive import DIRECTORY, require_content
        path = reference_file(base, parent['file'], 'full plan for layout matching')
        full = json.loads(checked_bytes(path, parent['sha256'], 'full plan').decode('utf-8-sig'), object_pairs_hook=unique_object)
        approval = require_content(path.parent / DIRECTORY, full, 'page-plan', calibrated=True)
        rubric = json.loads(approval['artifacts']['rubric'].lstrip('\ufeff'))
        slides = list(information_pages(full).values())
        for key, item in source_report(full, path.parent, partial=True)['references'].items():
            sources[key] = {'image': str(path.parent / item['image']), 'sha256': item['sha256']}
    matches = layout_rows(slides, sources, rubric)
    for page, slide in pages.items():
        ref = primary(slide)
        if ref:
            proof[page][checks]['layout'] = matches[ref]
            if 'visual' in proof[page][checks]:
                proof[page][checks]['visual']['reference_image'] = sources[ref]['image']
        sequence = proof[page][checks].get('sequence')
        if sequence and ref:
            sequence['compare_sources'] = [p for p in sequence['peers'] if primary(pages[p]) and
                                           matches[primary(pages[p])]['source_structure'] != matches[ref]['source_structure']]


def valid_match(note, row):
    if note.get('choice') not in row['accepted_choices']:
        return False
    observations = []
    for kind in ('entry', 'route'):
        item = note.get(kind)
        if not isinstance(item, dict) or not words(item.get('observation')):
            return False
        try:
            for k in ('reference_region', 'output_region'):
                require_region(item.get(k), k)
        except ValueError:
            return False
        observations.append(fact_key(item['observation']))
    return observations[0] != observations[1]


def blind_ticket(stage, page, proof, match):
    return digest([stage, page, proof['screenshot_sha256'], [(k,v['sha256']) for k,v in match['options'].items()],
                   match['accepted_choices'], match['source_structure']])


def first_read(root, stage, page, proof, match):
    from review_archive import DIRECTORY, rounds
    ticket = blind_ticket(stage, page, proof, match)
    archive = root / DIRECTORY
    history = rounds(archive / 'blind-layout' / ticket, 'first', page)
    if not history:
        raise ValueError(f'{stage} page {page}: run blind-layout and record-layout with the independent first reading before opening the keyed checklist')
    record = history[0]
    checksum = record['artifacts']['reviewer_file_sha256']
    raw = checked_bytes(archive / 'reviewer-files' / (checksum+'.json'), checksum, 'original blind review')
    note = json.loads(raw.decode('utf-8-sig'), object_pairs_hook=unique_object)[page]
    if note != record['report'] or note.get('ticket') != ticket:
        raise ValueError(f'{stage} page {page}: the archived first reading differs from the submitted original')
    return note


def record_first(root, stage, rows, raw, checksum, checks, author):
    from review_archive import DIRECTORY, record, rounds
    if hashlib.sha256(raw).hexdigest() != checksum:
        raise ValueError('Use the unchanged blind review file and the SHA-256 supplied by its reviewer')
    notes = json.loads(raw.decode('utf-8-sig'), object_pairs_hook=unique_object)
    if not isinstance(notes, dict) or not notes:
        raise ValueError('Provide the independent blind review keyed by page number')
    archive = root / DIRECTORY
    verified = {}
    for page, note in notes.items():
        proof = rows.get(page, {})
        match = proof.get(checks, {}).get('layout')
        if not match or not isinstance(note, dict) or not independent_reviewer(note.get('reviewer'), proof.get(author)):
            raise ValueError(f'{stage} page {page}: this blind reading requires an independent reviewer')
        ticket = blind_ticket(stage, page, proof, match)
        if (note.get('ticket') != ticket or note.get('screenshot_sha256') != proof['screenshot_sha256']
                or note.get('status') not in ('passed','failed') or not words(note.get('observation'))):
            raise ValueError(f'{stage} page {page}: submit a first judgment on the current screen and candidate set')
        if note['status'] == 'passed' and (not isinstance(note.get('choice'), str)
                                          or note['choice'] not in match['options']):
            raise ValueError(f'{stage} page {page}: copy the full R-prefixed board label as a JSON string in choice. '
                             'The original reviewer must supply the same selection and evidence.')
        if note['status'] == 'passed' and not valid_match(note, {'accepted_choices': list(match['options'])}):
            raise ValueError(f'{stage} page {page}: support the chosen option with its entry and reading route or record a failure')
        if (rounds(archive / 'blind-layout' / ticket, 'first', page)
                and first_read(root, stage, page, proof, match) != note):
            raise ValueError(f'{stage} page {page}: a different first reading is already on record for this screen')
        verified[page] = (proof, match, ticket)
    original = archive / 'reviewer-files' / (checksum+'.json')
    original.parent.mkdir(parents=True, exist_ok=True)
    try:
        with original.open('xb') as handle:
            handle.write(raw)
    except FileExistsError:
        checked_bytes(original, checksum, 'blind review')
    for page,(proof,match,ticket) in verified.items():
        note = notes[page]
        record(archive / 'blind-layout' / ticket, 'first', page, {'ticket':ticket}, note['reviewer'],
               'passed' if note['status'] == 'passed' else 'returned', note, artifacts={'reviewer_file_sha256':checksum})
        if first_read(root, stage, page, proof, match) != note:
            raise ValueError(f'{stage} page {page}: a different first reading is already on record for this screen')
    return sorted(verified, key=int)


def check_first_verdict(root, stage, page, proof, match, reviewer, verdict):
    first = first_read(root, stage, page, proof, match)
    if first['reviewer'] != reviewer:
        raise ValueError(f'{stage} page {page}: retain the independent first reader for the layout verdict')
    if verdict.get('status') == 'passed' and (first['status'] != 'passed'
            or any(first.get(key) != verdict.get(key) for key in ('choice','entry','route'))):
        raise ValueError(f'{stage} page {page}: a keyed pass cannot replace the original blind judgment')


def blind_form(root, stage, proof, checks):
    """Offer only anonymized original thumbnails and actual output screens before the keyed checklist."""
    from PIL import Image, ImageDraw, ImageOps
    from revise_project import atomic_write
    from style_review import png_bytes
    result = {}
    for page, row in proof.items():
        match = row.get(checks, {}).get('layout')
        if not match:
            continue
        options = list(match['options'].items())
        version = digest([(key, src['sha256']) for key, src in options])
        boards = []
        for offset in range(0, len(options), 8):
            group = options[offset:offset+8]
            path = root / 'review-history' / 'comparisons' / f'{version}-{offset}-choices.png'
            if not path.is_file():
                path.parent.mkdir(parents=True, exist_ok=True)
                cols = min(2, len(group))
                board = Image.new('RGB', (440*cols, 280*((len(group)+cols-1)//cols)), '#eee')
                draw = ImageDraw.Draw(board)
                for i, (key, src) in enumerate(group):
                    x, y = i%cols*440, i//cols*280
                    draw.text((x+6, y+3), key, fill='#222')
                    with Image.open(src['image']) as im:
                        thumb = ImageOps.contain(im.convert('RGB'), (428, 252), Image.Resampling.LANCZOS)
                    board.paste(thumb, (x+(440-thumb.width)//2, y+22))
                atomic_write(path, png_bytes(board))
            boards.append(str(path))
        result[page] = {'ticket': blind_ticket(stage,page,row,match),
                        'screen': str(root / ('screenshots' if stage == 'html' else 'ppt-render') / f'{int(page):02}.png'),
                        'screenshot_sha256': row['screenshot_sha256'], 'reference_boards': boards,
                        'choice_format':'Copy the full board label including R as a string. Review entry and route separately.',
                        'reviewer':'', 'status':'pending', 'observation':'', 'choice': None, 'entry': None, 'route': None}
    return result
