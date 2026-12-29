"""Plan and independently check what an audience can learn on each information slide."""
from math import hypot
from decimal import Decimal, DecimalException, ROUND_HALF_UP, localcontext
import unicodedata
import re
import xml.etree.ElementTree as ET
import zipfile

import information_density as density
import supporting_copy
import visual_finish
from information_density import compact, words
from information_layout import valid_match
from production_policy import poster_review_applies, recorded
from project_state import Q, checked, digest, read
from reference_fidelity import require_region


CHECKS = 'reading_checks'
AUTHOR = 'reading_author'
DISPLAY_ROLES = {'cover', 'transition', 'closing', 'poster', 'quiet'}


def information_pages(plan):
    result = {}
    for number, slide in enumerate(plan.get('slides', []), 1):
        role = slide.get('reading_role')
        if role is not None and role not in DISPLAY_ROLES | {'information'}:
            raise ValueError(f"{slide['id']}: unknown reading_role {role!r}")
        density = slide.get('design', {}).get('density', {}).get('mode')
        family = slide.get('page_style', {}).get('family')
        if role in DISPLAY_ROLES and ('reading' in slide or density == 'information' or family == 'information'):
            raise ValueError(f"{slide['id']}: resolve the conflicting information and display roles")
        if role in DISPLAY_ROLES:
            continue
        if (role == 'information' or 'reading' in slide or density == 'information'
                or family == 'information' or family in plan.get('content_intake', {}).get('information_families', [])):
            result[str(number)] = slide
        elif density not in ('quiet', 'poster') and family not in DISPLAY_ROLES and not poster_review_applies(plan, slide):
            result[str(number)] = slide
    return result


def validate_reading_plan(plan):
    """Anchors point into the actual proposed on-slide copy or visuals, never into notes."""
    pages = information_pages(plan)
    for slide in pages.values():
        points = slide.get('reading')
        page = slide['id']
        if not isinstance(points, list) or not points:
            raise ValueError(f'{page}: give the audience question, answer and on-slide evidence in slide.reading (content-intake.md)')
        questions = set()
        for point in points:
            if not isinstance(point, dict):
                raise ValueError(f'{page}: each reading point needs a question, answer and evidence')
            question, answer = compact(point.get('question')), compact(point.get('answer'))
            if (not recorded(point.get('question')) or not recorded(point.get('answer'))
                    or question in questions or answer == question):
                raise ValueError(f'{page}: give each distinct question a concrete answer')
            questions.add(question)
            density.evidence_on_slide(slide, point.get('evidence'))
    return pages


def reader_questions(pages, report, rubric):
    """Map pre-candidate questions in the frozen rubric to pages in the independent verdict."""
    tasks = rubric.get('reading_tasks', {})
    mapping = report.get('reading_map', {})
    if not isinstance(tasks, dict) or not isinstance(mapping, dict):
        raise ValueError('Use reading_tasks in the frozen rubric and reading_map in the independent report')
    if mapping.keys() != {s['id'] for s in pages.values()}:
        raise ValueError('The independent reading_map must cover each actual information page')
    for key, task in tasks.items():
        if not isinstance(task, dict) or not all(recorded(task.get(f)) for f in ('question', 'basis', 'pass_if')):
            raise ValueError(f'{key}: locate the original audience question and freeze what would answer it')
    result, used = {}, set()
    for page, ids in mapping.items():
        if (not isinstance(ids, list) or not ids or any(not isinstance(i, str) or i not in tasks for i in ids)
                or len(set(ids)) != len(ids)):
            raise ValueError(f'{page}: map the page to the actual questions in the frozen rubric')
        used.update(ids)
        result[page] = [tasks[i] for i in ids]
    if used != tasks.keys():
        raise ValueError('Original audience questions have no information page: ' + ', '.join(sorted(tasks.keys()-used)))
    return result


def check_pilot_questions(plan, plan_dir, questions, limits, criteria):
    parent_ref = plan.get('content_intake', {}).get('pilot_parent')
    if parent_ref is None:
        return
    from reference_fidelity import checked_bytes, reference_file, unique_object
    from review_archive import DIRECTORY, require_content
    import json
    path = reference_file(plan_dir, parent_ref.get('file'), 'full plan for reading trial')
    parent = json.loads(checked_bytes(path, parent_ref.get('sha256'), 'full plan').decode('utf-8-sig'),
                        object_pairs_hook=unique_object)
    approval = require_content(path.parent / DIRECTORY, parent, 'page-plan', calibrated=True)
    report, rubric = json.loads(approval['report'].lstrip('\ufeff')), json.loads(approval['artifacts']['rubric'].lstrip('\ufeff'))
    parent_pages = information_pages(parent)
    full = reader_questions(parent_pages, report, rubric)
    parent_limits = density.review_plan(parent, parent_pages, report, rubric, base=path.parent)
    parent_slides = {s['id']: s for s in parent_pages.values()}
    for slide in plan['slides']:
        page = slide['id']
        if questions.get(page) != full.get(page):
            raise ValueError(f'{page}: keep the approved full-plan reading questions in the single-page trial')
        if limits.get(page) != parent_limits.get(page):
            raise ValueError(f'{page}: keep the full-plan information minimum in the single-page trial')
        if page in parent_slides and (density.primary_reference(slide), density.reference_signature(slide, criteria)) != (
                density.primary_reference(parent_slides[page]), density.reference_signature(parent_slides[page], rubric)):
            raise ValueError(f'{page}: keep the approved full-plan composition reference in the single-page trial')


def closest_peer(layouts, page):
    """Suggest comparable figure arrangements; their suitability is decided on the renders."""
    anchors = layouts[page]
    if len(anchors) < 2:
        return None

    def distance(a, b):
        return hypot(a[0] - b[0], a[1] - b[1]) + .25 * abs(a[2] - b[2])

    def separation(left, right):
        cost = [min(distance(a, b) for b in right) for a in left]
        return sum(d*a[2] for d, a in zip(cost, left)) / sum(a[2] for a in left)

    candidates = []
    for other, targets in layouts.items():
        if other == page or len(targets) < 2 or abs(len(targets)-len(anchors)) > 1:
            continue
        # Mirroring a photograph and its captions often leaves the same reading sequence.
        for points, penalty in ((targets, 0), ([(1-x, y, w) for x, y, w in targets], .015)):
            score = max(separation(anchors, points), separation(points, anchors)) + penalty
            if score <= .13:
                candidates.append((score, abs(int(page)-int(other)), int(other)))
    return str(min(candidates)[2]) if candidates else None


def native_paragraphs(file):
    from verify_pptx import A, ordered_slides
    with zipfile.ZipFile(file) as package:
        return {str(i): [''.join(t.text or '' for t in paragraph.iter(f'{{{A}}}t'))
                         for paragraph in ET.fromstring(package.read(part)).iter(f'{{{A}}}p')]
                for i, part in enumerate(ordered_slides(package), 1)}


def add_checks(root, build, plan, stage, rows, report, rubric):
    pages = validate_reading_plan(plan)
    independent = reader_questions(pages, report, rubric)
    limits = (density.review_plan(plan, pages, report, rubric, base=(root / build.get('photo_plan_base', '.')).resolve())
              if build.get('information_density_protocol') == density.PROTOCOL else {})
    if not pages:
        return
    if [s['id'] for s in plan['slides']] != [row['id'] for row in build['pages']]:
        raise ValueError('The reading review needs the same slide order as the current build')
    preview = read(root / 'preview-report.json')
    contracts = read(root / 'project/layout-contracts.json')['pages'] if build.get('visual_finish_review') else {}
    native = native_paragraphs(read(root / 'export-manifest.json')['pptx']) if stage == 'ppt' else {}
    fingerprints = {p: rows[p]['screenshot_sha256'] for p in pages}
    layouts = {}
    width, height = build['canvas']
    for page, slide in pages.items():
        index = int(page)-1
        svg = ET.parse(checked(root, build['pages'][index]['svg'])).getroot()
        bounds = preview['pages'][index].get('layout', {}).get('bounds', {})
        anchors = []
        for el in svg.iter():
            if (el.tag != Q+'image' and not el.get('data-pptx-replace-with') and not el.get('data-pptx-native')):
                continue
            box = bounds.get(el.get('id'))
            if not box:
                continue
            w, h = box['w']/width, box['h']/height
            if .006 <= w*h <= .80:
                anchors.append(((box['x'] + box['w']/2)/width, (box['y'] + box['h']/2)/height, (w*h)**.5))
        layouts[page] = anchors
        visible = native[page] if stage == 'ppt' else [''.join(el.itertext()) for el in svg.iter(Q+'text')]
        checks = {f'task-{i}': {**task, 'title': slide['title'], 'text': visible}
                  for i, task in enumerate(independent[slide['id']], 1)}
        covered = {compact(item['question']) for item in checks.values()}
        for i, point in enumerate(slide['reading'], 1):
            if compact(point['question']) not in covered:
                checks[f'question-{i}'] = {'question': point['question'], 'title': slide['title'], 'text': visible}
        if slide['id'] in limits:
            checks['information'] = {'minimum_facts': limits[slide['id']], 'title': slide['title'], 'text': visible}
        if build.get('visual_finish_review'):
            screen = root / ('screenshots' if stage == 'html' else 'ppt-render') / f'{int(page):02}.png'
            checks['visual'] = visual_finish.evidence(slide, svg, bounds, contracts[page], page, screen, build['canvas'])
        rows[page][CHECKS] = checks
        rows[page][AUTHOR] = plan['content_intake']['author']
    if len(pages) > 1:
        for page in pages:
            rows[page][CHECKS]['sequence'] = {'page': page, 'peers': [p for p in pages if p != page],
                'suggested_peer': closest_peer(layouts, page), 'screens_digest': digest(fingerprints)}


def observation_fields(row):
    if 'jobs' in row:
        return ('readback', 'hierarchy', 'comparison')
    if 'text_edges' in row:
        return ('alignment', 'lettering', 'background', 'composition')
    if 'accepted_choices' in row:
        return ('choice', 'entry', 'route')
    if 'minimum_facts' in row:
        return ('facts',)
    if 'peers' in row:
        fields = ('peer', 'relationship', 'decision', 'suggestion_observation')
        return fields + (('source_difference', 'output_difference') if row.get('compare_sources') else ())
    if 'question' in row and 'text' in row:
        return ('answer', 'anchor')
    return ()


NUMBER = re.compile(
    r'(?<![a-zA-Z0-9_])(?P<number>(?:[+-]\s*)?(?:(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?|\.\d+)(?:[Ee][+-]?\d+)?)'
    r'(?:\s*(?P<scale>个百分点|[%‰‱]))?')
HAN_NUMBER = re.compile(r'[零〇一二两三四五六七八九十百千万亿]')
ALIASES = {
    '毫秒':'ms', '秒':'s', '秒钟':'s', '微秒':'μs', '纳秒':'ns',
    '千米':'km', '公里':'km', '厘米':'cm', '毫米':'mm', '米':'m', '微米':'μm', '纳米':'nm',
    '平方米':'m2', '平方厘米':'cm2', '平方毫米':'mm2', '平方千米':'km2', '立方米':'m3',
    '立方厘米':'cm3', '立方毫米':'mm3', '米/秒':'m/s', '千米/小时':'km/h', '公里/小时':'km/h',
    '千克':'kg', '公斤':'kg', '克':'g', '毫克':'mg', '微克':'μg', '毫升':'mL', '升':'L',
    '千帕':'kPa', '兆帕':'MPa', '帕斯卡':'Pa', '摄氏度':'°C', '开尔文':'K',
    '千瓦':'kW', '瓦特':'W', '千赫兹':'kHz', '赫兹':'Hz', '兆赫兹':'MHz', '分贝':'dB',
    'ml':'mL', 'μl':'μL', '微升':'μL', '牛顿':'N', '兆瓦':'MW', '毫瓦':'mW', '米/秒2':'m/s2',
}
# Longest token first. NFKC maps µ to μ, ℃ to °C and m² to m2.
_CHINESE = sorted((k for k in ALIASES if not k.isascii() and k not in ('升','μl')),key=len,reverse=True)
_SYMBOLS = sorted(set(ALIASES.values())|{'m/s2','cm/s','mm/s','MB','GB','ml','μl','W'},key=lambda k:(-len(k),k))
_POWER_LABEL = re.compile('(?:'+'|'.join(re.escape(k) for k in _CHINESE+_SYMBOLS if k[-1].isdigit())+
                          r'|[·⋅]\s*(?:[cmμ]?m-2|(?:min|[shd])-1))(?![0-9])')
_BASE = ('|'.join(map(re.escape,_CHINESE))+r'|升(?!至|高|温|降|级|幅|到|起)|(?:'+
         '|'.join(map(re.escape,_SYMBOLS))+r')(?![a-zA-Z0-9μ])')
_TIME_DENOM = r'(?:分钟|小时|天|日|秒|(?:min|[shd])(?![a-zA-Z0-9]))'
_AREA_DENOM = r'(?:[cmμ]?m2|平方米|平方厘米|平方毫米)'
_AREA_TIME = (r'/\s*\(\s*'+_AREA_DENOM+r'\s*[·⋅]\s*'+_TIME_DENOM+r'\s*\)'
              r'|[·⋅]\s*[cmμ]?m-2(?:\s*[·⋅]\s*(?:min|[shd])-1)?')
MEASURE = ('(?:'+_BASE+r')(?:\s*(?:'+_AREA_TIME+
           r'|/\s*(?:'+_TIME_DENOM+'|'+_BASE+r')(?:\s*/\s*'+_TIME_DENOM+r')?))?')
UNIT = re.compile(r'\s*(' + MEASURE + ')')
# Bind an immediately adjacent column heading only. Never borrow a unit
# from an arbitrary location later on the page.
HEADING = re.compile(r'(?:\(\s*(' + MEASURE + r'|[%‰‱])\s*\)|/\s*(' +
                     MEASURE + r'|[%‰‱]))\s*(?:为|是|:|=)?\s*$')
SCALES = {'%':100, '‰':1000, '‱':10000, '个百分点':100}
RATIO = re.compile(r'\s*([+-]?\d+(?:\.\d+)?)\s*(?:/|÷|divided by|除以)\s*([+-]?\d+(?:\.\d+)?)'
                   r'(?:\s*[×*]\s*(?:100\s*%|1000\s*‰|10000\s*‱))?'
                   r'(?:\s*(?:=|≈|is|等于|约为)\s*([+-]?\d+(?:\.\d+)?)\s*([%‰‱])?)?\s*[.。]?\s*', re.I)


def normalized(value):
    return unicodedata.normalize('NFKC', value).replace('−', '-')


_BOUND = re.compile(r'(不超过|未超过|不高于|不低于|不大于|不小于|不少于|不多于|'
                    r'超过|高于|低于|至少|至多|小于|大于|少于|多于|[≤≥≠]|(?<![-=])[<>]=?)\s*$')
_LIMITS = {token:meaning for meaning,tokens in [
    ('≤','不超过 未超过 不高于 不大于 不多于 至多 ≤ <='),
    ('≥','不低于 不小于 不少于 至少 ≥ >='),
    ('>','超过 高于 大于 多于 >'),('<','低于 小于 少于 <'),('≠','≠')]
    for token in tokens.split()}


def single_bound(value):
    """Compare explicit, simple limit labels only. Do not infer a threshold from prose."""
    text = normalized(value)
    n = NUMBER.search(text)
    if n and not NUMBER.search(text,n.end()):
        bound = _BOUND.search(text,max(0,n.start()-12),n.start())
        if bound:
            return _LIMITS.get(bound[1])
    return None


def includes_quote(quote, paragraph):
    """Do not let a clipped quote turn -15% into 5% or make the sign disappear."""
    text = normalized(paragraph)
    quoted = normalized(quote)
    key = compact(quoted)
    chain = compact(text)
    pos = chain.find(key)
    if pos == -1 or not any(c.isdigit() for c in key):
        return pos >= 0 and bool(key)
    protected = set()
    units = []
    def index(offset):
        return len(''.join(text[:offset].split()).casefold())
    # A unit exponent must not become a stand-alone reading.
    for u in _POWER_LABEL.finditer(text):
        protected.add(index(u.end()-1))
    for m in NUMBER.finditer(text):
        bound = _BOUND.search(text,max(0,m.start()-12),m.start())
        start = index(bound.start() if bound else m.start())
        end = index(m.end())
        protected.update(range(start + 1, end))
        if not m['scale'] and (suffix := UNIT.match(text,m.end())):
            stop = index(suffix.end())
            # A bare numeric locator may still identify the value. A partial
            # unit changes the reading (3 m cut out of 3 ms, or m from m²).
            protected.update(range(end+1,stop))
            units.append((end,stop,suffix[1]))
    raw_key=''.join(quoted.split())
    while pos >= 0:
        stop=pos+len(key)
        if (pos not in protected and stop not in protected and
                all(canonical_unit(raw_key[first-pos:last-pos])==canonical_unit(label) for first,last,label in units
                    if pos<=first and stop>=last and len(raw_key)==len(key))):
            return True
        pos = chain.find(key, pos+1)
    return False


def canonical_unit(unit):
    if unit in ALIASES or not unit:
        return ALIASES.get(unit,unit)
    unit=''.join(unit.split()).replace('⋅','·')
    unit=re.sub(r'/\(([^()·]+)·([^()·]+)\)$',r'/\1/\2',unit)
    unit=re.sub(r'·([cmμ]?m)-2',r'/\g<1>2',unit)
    unit=re.sub(r'·(min|[shd])-1$',r'/\1',unit)
    aliases={'分钟':'min','小时':'h','日':'d','天':'d'}
    return '/'.join(ALIASES.get(k,aliases.get(k,k)) for k in unit.split('/'))


def numeric_tokens(text):
    """Recognise explicit units, including a shared header or tail on an adjacent pair."""
    s = normalized(text)
    readings = []
    # In a heading without an adjacent number, NFKC can turn a superscript
    # after a non-ASCII letter into what appears to be a separate reading.
    powers={part.end()-1 for part in _POWER_LABEL.finditer(s)}
    consumed = 0
    for m in NUMBER.finditer(s):
        if m.start()<consumed or m.start() in powers:
            continue
        num = Decimal(''.join(m['number'].split()).replace(',', ''))
        unit,kind,consumed = m['scale'],None,m.end()
        if not unit and (suffix := UNIT.match(s,m.end())):
            unit,kind,consumed = canonical_unit(suffix[1]),'suffix',suffix.end()
        if not unit and (header := HEADING.search(s, max(0,m.start()-32), m.start())):
            unit,kind = canonical_unit(header[1] or header[2]),'heading'
        readings.append([num,unit,kind,m.start(),consumed])
    # Do not propagate units across statements, intervening labels or percentages.
    for first,second in zip(readings,readings[1:]):
        if s[first[4]:second[3]].strip().casefold() not in ('与','和','及','、','and'):
            continue
        if first[1] is None and second[2]=='suffix':
            first[1]=second[1]
        if second[1] is None and first[2]=='heading' and first[1] not in SCALES:
            second[1]=first[1]
    return {(n,u) for n,u,*_ in readings}


def ratio_agrees(numerator,denominator,number,scale):
    if not denominator or scale not in (None,'%','‰','‱'):
        return False
    try:
        precision = Decimal(1).scaleb(number.as_tuple().exponent)
        result = numerator*SCALES.get(scale,1)/denominator
        return result.quantize(precision,rounding=ROUND_HALF_UP) == number
    except DecimalException:
        return False


def ratio_matches(operation, shown, missing):
    """Check the common two-number ratio shorthand only. Never evaluate arbitrary text."""
    if len(missing) != 1:
        return False
    numerator, denominator = map(Decimal, operation.group(1,2))
    value, unit = next(iter(missing))
    if (not denominator or (numerator,None) not in shown or (denominator,None) not in shown
            or unit not in (None,'%','‰','‱')):
        return False
    return (ratio_agrees(numerator,denominator,value,unit) and
            (operation[3] is None or ratio_agrees(numerator,denominator,Decimal(operation[3]),operation[4])))


_VALUE = (r'([+-]?\s*(?:(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?|\.\d+))\s*'
          r'(个百分点|[%‰‱]|' + MEASURE + r')?')
_SUM = re.compile(r'\s*'+_VALUE+r'\s*([+\-加减])\s*'+_VALUE+r'\s*(?:=|等于)\s*'+_VALUE+r'\s*[.。]?\s*')
_GAP_RATIO = re.compile(r'\s*\(\s*'+_VALUE+r'\s*(?:-|减)\s*'+_VALUE+
                        r'\s*\)\s*(?:/|÷|除以)\s*'+_VALUE+
                        r'(?:\s*[×*]\s*100\s*%)?\s*(?:=|≈|等于|约为)\s*'+_VALUE+r'\s*[.。]?\s*')


def operand(operation,i):
    number=Decimal(''.join(operation[i].split()).replace(',',''))
    return number,canonical_unit(operation[i+1])


def source_units(shown,number,unit):
    return {u for n,u in shown if n==number and (unit is None or unit==u)}


def gap_ratio_matches(operation,shown,requested,missing):
    """Check the arithmetic of (A - B) / C, leaving the choice of baseline to review."""
    a,b,c,result=[operand(operation,i) for i in (1,3,5,7)]
    if not set.intersection(*(source_units(shown,*t) for t in (a,b,c))):
        return False
    with localcontext() as context:
        context.prec=max(len(operation[0])+3,32)
        gap=a[0]-b[0]
        if not ratio_agrees(gap,c[0],*result):
            return False
        if missing:
            return len(missing)==1 and ratio_agrees(gap,c[0],*next(iter(missing)))
        return not requested or any(ratio_agrees(gap,c[0],*t) for t in requested)


def sum_matches(operation,shown,requested,missing):
    """Check an explicit same-unit A ± B = C. No evaluation of free-form expressions."""
    a,ua=operand(operation,1)
    b,ub=operand(operation,4)
    result,ur=operand(operation,6)
    subtract=operation[3] in ('-','减')
    with localcontext() as context:
        context.prec=max(len(operation[0])+3,32)
        if (a-b if subtract else a+b)!=result:
            return False
    first,second=source_units(shown,a,ua),source_units(shown,b,ub)
    # In an explicit difference of two percentages, report a gap in points.
    # A relative change needs its own denominator.
    targets={'个百分点' if subtract and u=='%' else u for u in first & second}
    if ('%' in first and '个百分点' in second or
            not subtract and '个百分点' in first and '%' in second):
        targets.add('%')
    for target in targets:
        if ur is not None and ur!=target:
            continue
        valid={(result,target)}
        if target not in SCALES:
            valid.add((result,None))
        if missing<=valid and (not requested or requested&valid):
            return True
    return False


def supports_values(answer, evidence, working):
    requested, shown = numeric_tokens(answer), numeric_tokens(evidence)
    if not words(working) and len(requested)==len(shown)==1:
        claim,source=single_bound(answer),single_bound(evidence)
        if claim and source and claim!=source:
            weaker = (source,claim) in (('>','≥'),('<','≤'))
            # A weaker description of a measurement can be true. Transcribing
            # a stated decision threshold must also preserve the equality case.
            if not weaker or re.search(r'阈值|判据|限值|合格条件|达标条件|准入条件|threshold|cutoff',answer+' '+evidence,re.I):
                return False
    missing = requested - shown
    missing -= {(n,None) for n,u in shown if u not in SCALES}
    if words(working):
        equation=re.sub(r'\(\s*([+-]?\s*(?:\d+(?:\.\d+)?|\.\d+))\s*\)',r'\1',normalized(working))
        if operation := _GAP_RATIO.fullmatch(equation):
            return gap_ratio_matches(operation,shown,requested,missing)
        if operation := _SUM.fullmatch(equation):
            return sum_matches(operation,shown,requested,missing)
    if not missing:
        return True
    # A reviewer can document a calculation or conversion. An ungrounded "checked"
    # must not justify a new number. This is an evidence link, not a proof of arithmetic.
    if not words(working):
        return False
    ratio = RATIO.fullmatch(normalized(working))
    if ratio:
        return ratio_matches(ratio, shown, missing)
    steps = numeric_tokens(working)
    if not steps:
        return False
    if not shown:
        return bool(missing <= steps and set(HAN_NUMBER.findall(evidence)) & set(HAN_NUMBER.findall(working)))
    if not steps & shown:
        return False
    return missing <= steps


def valid_observation(note, row):
    if 'jobs' in row:
        return supporting_copy.observed(note, row)
    if 'text_edges' in row:
        return visual_finish.observed(note, row)
    if 'accepted_choices' in row:
        return note['status'] != 'passed' or valid_match(note, row)
    if 'minimum_facts' in row:
        return note['status'] != 'passed' or density.observed_facts(note, row, observed_answer)
    if 'peers' in row:
        # Failed or undecided reviews must be recordable even before the cause is known.
        if note['status'] != 'passed':
            return True
        peer = str(note.get('peer', ''))
        if row.get('compare_sources') and (peer not in row['compare_sources']
                or not recorded(note.get('source_difference')) or not recorded(note.get('output_difference'))
                or density.fact_key(note['source_difference']) == density.fact_key(note['output_difference'])):
            return False
        return (peer in row['peers'] and (not row['suggested_peer'] or peer == row['suggested_peer']
                                       or recorded(note.get('suggestion_observation')))
                and recorded(note.get('relationship'))
                and note.get('decision') in ('distinct', 'purposeful-repeat'))
    if 'question' not in row or 'text' not in row or note['status'] != 'passed':
        return True
    answer = compact(note.get('answer'))
    if not answer or answer == compact(row['question']):
        return False
    return observed_answer(note, row['title'], row['text'])


def observed_answer(note, title, text):
    if not recorded(note.get('answer')):
        return False
    anchor = note.get('anchor')
    if not isinstance(anchor, dict):
        return False
    if set(anchor) in ({'quote'}, {'quote', 'working'}):
        quote = compact(anchor['quote'])
        return bool(quote and compact(normalized(anchor['quote'])) != compact(normalized(title))
                    and any(includes_quote(anchor['quote'], p) for p in text)
                    and supports_values(note['answer'], anchor['quote'], anchor.get('working')))
    if set(anchor) in ({'region', 'detail'}, {'region', 'detail', 'working'}) and recorded(anchor['detail']):
        try:
            require_region(anchor['region'], 'observable detail')
            return supports_values(note['answer'], anchor['detail'], anchor.get('working'))
        except ValueError:
            return False
    return False


def sequence_boards(root, stage, rows):
    """Build portable contact sheets from the same screens that the verdict is bound to."""
    from PIL import Image, ImageDraw, ImageOps
    from revise_project import atomic_write
    from style_review import png_bytes

    pages = [page for page, proof in rows.items() if 'sequence' in proof.get(CHECKS, {})]
    folder = root / 'review-history' / 'comparisons'
    source = root / ('screenshots' if stage == 'html' else 'ppt-render')
    result = []
    for start in range(0, len(pages), 16):
        batch = pages[start:start+16]
        version = digest([stage, [(page, rows[page]['screenshot_sha256']) for page in batch]])
        path = folder / f'{version}-information.png'
        if not path.is_file():
            folder.mkdir(parents=True, exist_ok=True)
            cols = min(4, len(batch))
            board = Image.new('RGB', (320*cols, 206*((len(batch)+cols-1)//cols)), '#e8e6e1')
            draw = ImageDraw.Draw(board)
            for j, page in enumerate(batch):
                x, y = j % cols * 320, j // cols * 206
                draw.text((x+6, y+3), f'{stage.upper()}  {page}', fill='#222222')
                with Image.open(source / f'{int(page):02}.png') as image:
                    thumb = ImageOps.contain(image.convert('RGB'), (308, 178), Image.Resampling.LANCZOS)
                board.paste(thumb, (x+(320-thumb.width)//2, y+22))
            atomic_write(path, png_bytes(board))
        result.append(str(path))
    return result
