"""Bounded Web probe of the shared UniUI DSL layout proposal contract."""
import argparse
from collections import Counter
import fcntl
import math
from pathlib import Path
import subprocess

from PIL import Image

from paper_layout_patch_v1 import apply, nodes, request
from paper_pipeline_v1.clients import OfficialClient, LegacyClient, ScopedClient, verify_release
from viewport_v3.errors import parse_json
from viewport_v3_live.client import StopRun, TerminalBatch
from viewport_v4.common import ROOT, read, save, sha
from viewport_v4.compiler import compose
from viewport_v4.live import ocr_evidence
from viewport_v8.probe import system_proxy

from .feedback import HtmlEmitter, compare

TARGETS = {'6': ['g01', 'g04'], '69': ['g01']}
MODELS = ('gpt-5.6-luna', 'glm-5.3-flash')
OUT = ROOT/'outputs'
INPUT = OUT/'html-paper-v1-dev5-20261109'
POSITIONS = OUT/'html-paper-v1-source-positions-v3-dev5-20261109'
SURFACES = OUT/'html-paper-v1-source-surfaces-v2-dev5-20261109'


def prepare(output):
    output.mkdir(exist_ok=False)
    bindings = {}
    sources = read(INPUT/'SOURCES.json')
    surfaces = {(row['model'], row['page']): row['after'] for row in read(SURFACES/'RESULTS.json')}
    study = read(INPUT/'PROTOCOL.json')
    verify_release(study['release_manifest'], study['release_sha256'])
    cases = {}
    for model in MODELS:
        cases[model] = {}
        for page, group_ids in TARGETS.items():
            original = Path(surfaces[(model, page)]['folder'])
            reference = Path(sources[page]['entry']['receipt']['reference'])
            capture = original/'render/GeneratedScreen.json'
            screenshot = original/'render/GeneratedScreen.png'
            folders = output/'crops'/model/page
            folders.mkdir(parents=True)
            images = []
            for group in sources[page]['entry']['preflight']['groups']:
                gid = group['id']
                if gid not in group_ids:
                    continue
                l,t,r,b = group['box']
                bounds = (math.floor(l), math.floor(t), math.ceil(r), math.ceil(b))
                for label, image in [('source', reference), ('current render', screenshot)]:
                    dest = folders/f'{gid}-{label.replace(" ", "-")}.png'
                    with Image.open(image) as im:
                        im.crop(bounds).save(dest)
                    bindings[str(dest)] = sha(dest)
                    images.append([gid+' '+label+'; crop viewport bounds '+str(bounds), str(dest)])
            for path in (reference, capture, screenshot, original/'shallow.json', original/'local.json',
                         original/'STRONG_GATE.json', original/'compile-proof.json'):
                bindings[str(path)] = sha(path)
            cases[model][page] = dict(source=str(original), images=images)
    for path in (INPUT/'SOURCES.json', Path(__file__).resolve(),
                 ROOT/'research/paper_layout_patch_v1.py', Path(__file__).with_name('compiler.py'),
                 Path(__file__).with_name('feedback.py'), ROOT/'renderers/html-layout-render.js'):
        bindings[str(path)] = sha(path)
    save(output/'PROTOCOL.json', dict(
        status='authorized_prepared', authorization_reference='User explicitly authorized paid continuation within the fixed development cohort.',
        targets=TARGETS, pages=list(TARGETS), models=MODELS, cases=cases, physical_cap_per_model=6,
        total_physical_cap=12, logical_requests=4, one_proposal_per_model_page=True,
        release_manifest=study['release_manifest'], release_sha256=study['release_sha256'], input_bindings=bindings,
        acceptance='Fixed DSL/ownership. No new geometry issue in revised group. Fewer group issues or lower matched-anchor error, with anchor error non-increasing. No SSIM selection.',
        scope='Post-hoc development probe, separate from Mobile v1 and earlier HTML arms.'))


def group_evidence(folder, entry, group_ids):
    diagnostics = read(folder/'render/GeneratedScreen.json')['diagnostics']
    checks = read(folder/'STRONG_GATE.json')['issues']
    local = {row['group_id']: row['root'] for row in read(folder/'local.json')['locals']}
    ocr = ocr_evidence(entry)
    output = []
    for group in entry['preflight']['groups']:
        gid = group['id']
        if gid not in group_ids:
            continue
        ids = {node['id'] for node in nodes(local[gid])}
        output.append(dict(group=group, accepted_root=local[gid], source_ocr=ocr[gid],
                           rendered_boxes=[row for row in diagnostics['dslGeometry'] if row['id'] in ids],
                           rendered_text=[row for row in diagnostics['dslTextFragments'] if row['id'] in ids],
                           issues=[row for row in checks if row.get('group') == gid]))
    return output


def gate_counts(folder, group):
    return Counter((row['code'], row.get('node'), row.get('other_node'))
                   for row in read(folder/'STRONG_GATE.json')['issues'] if row.get('group') == group)


def acceptance(before_folder, before, after_folder, after, group):
    old, new = gate_counts(before_folder, group), gate_counts(after_folder, group)
    def anchor_errors(assessment):
        return {ident: sum(row['center_error_xy']) for ident, row in assessment['source_text_anchors'].items()
                if row['group'] == group}
    a, b = anchor_errors(before), anchor_errors(after)
    old_error, new_error = sum(a.values()), sum(b.values())
    matched = a.keys() == b.keys() and bool(a)
    accepted = (matched and not (new-old) and new_error <= old_error + 1
                and (new_error < old_error-1 or new.total() < old.total()))
    return dict(group=group, accepted=accepted, geometry_before=old.total(), geometry_after=new.total(),
                anchors=len(a.keys() & b.keys()), error_before=old_error, error_after=new_error)


def study_case(client, protocol, sources, model, page, root, emit):
    case = protocol['cases'][model][page]
    folder = Path(case['source'])
    entry = sources[page]['entry']
    group_ids = protocol['targets'][page]
    initial = read(folder/'local.json')
    shallow = read(folder/'shallow.json')
    before = compare(folder, entry)
    root.mkdir()
    result = dict(status='not_run', before=before, after=before)
    try:
        body, bindings = request(model, group_evidence(folder, entry, group_ids),
                                 [(label, Path(path)) for label, path in case['images']])
        text, _ = client.call(f'p{page}-layout-patch-v1', body, bindings)
        (root/'response.txt').write_text(text, encoding='utf-8')
        value, errors = parse_json(text, 'layout_patch')
        if errors:
            result.update(status='invalid_json', errors=errors)
            return result
        try:
            revised = apply(initial, group_ids, value)
            compose(shallow, revised, entry['preflight'])
        except (ValueError, KeyError, TypeError, AssertionError) as exc:
            result.update(status='invalid_patch', error=str(exc))
            return result
        if initial == revised:
            result['status'] = 'no_patch'
            return result
        candidate = emit(root/'candidate', shallow, revised, entry)
        after = compare(candidate, entry)
        checks = [acceptance(folder, before, candidate, after, group) for group in group_ids]
        approved = {row['group'] for row in checks if row['accepted']}
        accepted = dict(locals=[item if item['group_id'] in approved else old for item, old
                                in zip(revised['locals'], initial['locals'], strict=True)])
        result.update(status='rejected_geometry', candidate=after, group_checks=checks)
        if approved:
            final = candidate if accepted == revised else emit(root/'accepted', shallow, accepted, entry)
            final_result = after if final == candidate else compare(final, entry)
            all_groups = [g['id'] for g in entry['preflight']['groups']]
            if (all(acceptance(folder, before, final, final_result, group)['accepted'] for group in approved)
                and all(not (gate_counts(final, group)-gate_counts(folder, group)) for group in all_groups)):
                result.update(status='accepted', accepted_groups=sorted(approved), after=final_result)
        return result
    except TerminalBatch as exc:
        result.update(status='provider_terminal', reason=str(exc))
        return result
    except StopRun as exc:
        result.update(status='provider_stop', reason=str(exc))
        return result
    except (ValueError, AssertionError, subprocess.SubprocessError) as exc:
        result.update(status='candidate_failed', reason=str(exc))
        return result
    finally:
        save(root/'RESULT.json', result)


def run(output, model, node, protocol_sha):
    path = output/'PROTOCOL.json'
    if sha(path) != protocol_sha:
        raise StopRun('PATCH_PROTOCOL_CHANGED')
    protocol = read(path)
    if (model not in protocol['models'] or protocol['targets'] != TARGETS
            or protocol['status'] != 'authorized_prepared' or protocol['physical_cap_per_model'] != 6):
        raise StopRun('PATCH_SCOPE_MISMATCH')
    for name, digest in protocol['input_bindings'].items():
        if sha(name) != digest:
            raise StopRun('PATCH_INPUT_CHANGED')
    dest = output/model
    dest.mkdir()
    with (dest/'process.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        raw = (OfficialClient(dest, model, 6, system_proxy()) if model == MODELS[0]
               else LegacyClient(dest, model, 6))
        client = ScopedClient(raw, lock, path, protocol_sha, protocol, model, 'full')
        emit = HtmlEmitter(node)
        sources = read(INPUT/'SOURCES.json')
        results = {page: {'status': 'not_run'} for page in TARGETS}
        try:
            for page in TARGETS:
                print(model, page, 'proposing', flush=True)
                result = study_case(client, protocol, sources, model, page, dest/f'page-{page}', emit)
                results[page] = result
                print(model, page, result['status'], flush=True)
                if result['status'] == 'provider_stop':
                    break
        finally:
            save(dest/'RESULTS.json', results)
            client.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('node')
    parser.add_argument('--model', choices=MODELS)
    parser.add_argument('--protocol-sha')
    args = parser.parse_args()
    if args.model:
        run(args.output.resolve(), args.model, args.node, args.protocol_sha)
    else:
        prepare(args.output.resolve())


if __name__ == '__main__':
    main()
