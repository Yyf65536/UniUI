"""Apply source-position feedback to the preserved HTML replay, with paired checks."""
import argparse
from collections import Counter
from pathlib import Path

from viewport_v4.common import read, save, sha

from .feedback import HtmlEmitter, compare
from .source_positions import repair


def group_quality(folder, assessment, group):
    issues = read(folder/'STRONG_GATE.json')['issues']
    failures = Counter((row['code'], row.get('node')) for row in issues if row.get('group') == group)
    anchors = assessment['source_text_anchors']
    member_ids = {row['id'] for row in read(folder/'compile-proof.json')['nodes']
                  if row['group'] == group}
    errors = {key: sum(value['center_error_xy']) for key, value in anchors.items() if key in member_ids}
    return failures, errors


def validate_changes(baseline, before, candidate, after, proposals):
    capture = read(candidate/'render/GeneratedScreen.json')['diagnostics']
    boxes = {row['id']: row['box'] for row in capture['dslGeometry']}
    approved = set()
    for proof in proposals:
        group = proof['group']
        before_issues, before_errors = group_quality(baseline, before, group)
        after_issues, after_errors = group_quality(candidate, after, group)
        keys = before_errors.keys() & after_errors.keys()
        delta = sum(before_errors[key]-after_errors[key] for key in keys)
        tracks = proof['measured_tracks']
        stable = all(abs((boxes[node][i+2]-boxes[node][i])-(prior[i+2]-prior[i])) <= 1
                     for node, prior in tracks.items() for i in (0, 1))
        new_issues = after_issues - before_issues
        accepted = (stable and not new_issues and before_errors.keys() == after_errors.keys()
                    and bool(keys) and delta > 0)
        proof.update(accepted=accepted, comparable_anchors=len(keys), total_center_error_reduction=delta,
                     footprints_preserved=stable, new_issues=[list(key) for key in new_issues])
        if accepted:
            approved.add(group)
    return approved


def gate_inventory(folder):
    return Counter((row['code'], row.get('group'), row.get('node'), row.get('other_node'))
                   for row in read(folder/'STRONG_GATE.json')['issues'])


def replay(pilot, shared, output, node):
    protocol = read(pilot/'PROTOCOL.json')
    sources = read(pilot/'SOURCES.json')
    output.mkdir(parents=True, exist_ok=False)
    emit = HtmlEmitter(node)
    for model in protocol['models']:
        for page in protocol['pages']:
            entry = sources[page]['entry']
            arm = read(shared/model/f'page-{page}'/'RESULT.json')['arms']['full']
            baseline = Path(arm['folder'])
            initial = read(baseline/'local.json')
            shallow = read(baseline/'shallow.json')
            diagnostics = read(baseline/'render/GeneratedScreen.json')['diagnostics']
            proposed, changes = repair(initial, entry, diagnostics)
            case = output/model/f'page-{page}'
            case.mkdir(parents=True)
            result = dict(baseline=arm, proposals=changes, local_sha256=sha(baseline/'local.json'),
                          new_api_calls=0, accepted_groups=[])
            if changes:
                candidate = emit(case/'candidate', shallow, proposed, entry)
                after = compare(candidate, entry)
                approved = validate_changes(baseline, arm, candidate, after, changes)
                result['candidate'] = after
                final, assessment = candidate, after
                if approved and approved != {item['group'] for item in changes}:
                    revised = dict(locals=[item if item['group_id'] in approved else original
                                         for item, original in zip(proposed['locals'], initial['locals'], strict=True)])
                    final = emit(case/'final', shallow, revised, entry)
                    assessment = compare(final, entry)
                    retained = [item for item in changes if item['group'] in approved]
                    if validate_changes(baseline, arm, final, assessment, retained) != approved:
                        approved.clear()
                        result['rollback_reason'] = 'combined_groups_failed_revalidation'
                if approved and gate_inventory(final) - gate_inventory(baseline):
                    approved.clear()
                    result['rollback_reason'] = 'new_geometry_issue'
                if approved:
                    result.update(final=assessment, accepted_groups=sorted(approved))
            result.setdefault('final', arm)
            save(case/'RESULT.json', result)
            print(model, page, len(changes), len(result['accepted_groups']), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('pilot', 'shared', 'output'):
        parser.add_argument(name, type=Path)
    parser.add_argument('node')
    args = parser.parse_args()
    replay(args.pilot.resolve(), args.shared.resolve(), args.output.resolve(), args.node)


if __name__ == '__main__':
    main()
