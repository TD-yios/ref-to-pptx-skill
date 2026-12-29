"""Attach an independent content report to a NEW plan copy. No approval or archive is made."""
import argparse
import json
from pathlib import Path

from content_gate import load
from production_review import object_at
from reference_fidelity import reference_file, unique_object
from review_archive import CONTENT_STAGES, check_receipt, sha_bytes


def bind(plan_path, stage, receipt, rubric, output=None):
    """Receipt and rubric are relative to the plan. Keep their exact original bytes."""
    if stage not in CONTENT_STAGES:
        raise ValueError('Choose an existing research, reference-study or page-plan review')
    plan_path = Path(plan_path).resolve(strict=True)
    base = plan_path.parent
    plan = object_at(load(plan_path), 'plan')
    intake = object_at(plan.get('content_intake'), 'content_intake')
    raw = reference_file(base, receipt, 'independent receipt').read_bytes()
    criteria = reference_file(base, rubric, 'original rubric').read_bytes()
    report = object_at(json.loads(raw.decode('utf-8-sig'), object_pairs_hook=unique_object), 'receipt')
    fields = ('reviewer', 'minimum', 'score', 'items', 'issues')
    missing = [k for k in fields if k not in report]
    if missing:
        raise ValueError('Missing in original receipt: ' + ', '.join(missing))
    review = {k: report[k] for k in fields}
    review.update(receipt=receipt, receipt_sha256=sha_bytes(raw), rubric={'file': rubric, 'sha256': sha_bytes(criteria)})
    if stage == 'reference-study':
        owner = object_at(intake.get('reference_study'), 'content_intake.reference_study')
        field = 'review'
    else:
        owner = intake
        field = 'research_review' if stage == 'research' else 'plan_review'
    owner[field] = review
    check_receipt(plan, stage, base)
    issues = review['issues']
    if not isinstance(issues, list) or not all(isinstance(i, str) and i.strip() for i in issues):
        raise ValueError('Preserve issues as a list of actual correction requests')
    below = review['score'] < review['minimum'] or any(i.get('critical') and i['score'] < 4 for i in review['items'])
    if below and not issues:
        raise ValueError('Ask the independent reviewer for the required corrections on this returned round')
    result = {'stage': stage, 'reviewer': review['reviewer'], 'receipt_sha256': review['receipt_sha256'],
              'issues': issues, 'archived': False, 'action': 'file-check-only'}
    if output is not None:
        path = Path(output)
        if path.parent.resolve(strict=True) != base or path.suffix.lower() != '.json' or ':' in path.name:
            raise ValueError('Use a new .json file in the same directory as the plan')
        body = json.dumps(plan, ensure_ascii=False, indent=2, allow_nan=False) + '\n'
        with path.open('x', encoding='utf-8', newline='\n') as handle:
            handle.write(body)
        result.update(action='new-plan-copy', output=str(path))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--stage', choices=CONTENT_STAGES, required=True)
    parser.add_argument('--receipt', required=True, help='Original score JSON relative to the plan')
    parser.add_argument('--rubric', required=True, help='Original rubric JSON relative to the plan')
    parser.add_argument('--output', type=Path, help='New adjacent plan JSON. Omit to check only.')
    args = parser.parse_args()
    try:
        result = bind(args.plan, args.stage, args.receipt, args.rubric, args.output)
    except (ValueError, OSError, KeyError, TypeError) as error:
        message = str(error)
        parser.error(message if message.startswith(args.stage + ':') else f'{args.stage}: {message}')
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
