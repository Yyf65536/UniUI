"""Fresh matched HTML generation with source-supported track and font planning."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from copy import deepcopy
import fcntl
import json
from pathlib import Path
import subprocess
from threading import BoundedSemaphore

from paper_pipeline_v1.clients import LegacyClient, OfficialClient, ScopedClient, verify_release
from paper_pipeline_v1.policy import LOCAL_BATCH
from paper_pipeline_v1.requests import request
from paper_pipeline_v1.stage import stage
from paper_backdrop_planes_v1 import planes
from paper_canvas_surface_v1 import surface, surround_color
from uniui.fullpage_metrics import load_srgb
from viewport_v3_live.client import StopRun, TerminalBatch
from viewport_v4.common import ROOT, read, save, sha
from viewport_v8.probe import system_proxy

from .deepseek_cap_probe import ExtendedPinnedLegacy
from .feedback import HtmlEmitter
from .matched_deepseek import dsl_emit
from .matched_form_recovery import validate
from .matched_ten import build_request, direct_compose, render
from .overall_ten_feedback import full_one, paired, request_counts
from .source_flow_replay_v7 import feedback


GUIDE = '''Plan typography and inner tracks jointly before emitting each group.
The ownership rectangle is a boundary, not the visible content rectangle. Place the inner content envelope at its source offset. Keep unused outer whitespace outside the inner track; do not center every group or paint its entire ownership frame.
Use source text starts as alignment anchors. Nearby starts may be an indented paragraph or nested item, not a new top-level column. For a row, its child widths, borders, padding and gaps must fit the inner row width. A spanning heading belongs above its columns. Repeated products share track widths and source row heights.
Font measurements below use this HTML backend's actual system-ui, serif and monospace fonts. Each candidate is [family, weight, measured advance at16px, size matching observed source line width]. They are hypotheses, not source font labels. Inspect the crop to choose family and weight; use the width estimate and observed glyph height together. Do not reuse RN font measurements for this HTML run.
Check each complete source line at the chosen initial font against the available width after subtracting padding, borders and sibling tracks. If it would wrap, correct the inner column allocation and choose source-supported initial typography together. Do not accept accidental wrapping and compensate by moving later paragraphs. Source line breaks and repeated baselines should determine paragraph lineHeight and row height. Preserve literal visible text and semantic hierarchy.
Use the observed surface bounds for filled bars and cards; a narrow surface is not a full-frame background. All coordinates in the ledger are viewport pixels; subtract the ownership origin for local offsets. No hidden overflow, clipping, omitted content, screenshot embedding or external assets.
'''


class PlanningClient:
    def __init__(self, client, case, slots):
        self.client, self.case, self.slots = client, case, slots

    def call(self, tag, body, images):
        body = deepcopy(body)
        required = body['text']['format']['schema']['properties']['groups']['required']
        content = body['input'][0]['content']
        content[:] = [block for block in content if 'SOURCE_INITIAL_WIDTH_BRACKETS=' not in block.get('text', '')]
        for block in content:
            text = block.get('text', '')
            if '\nSOURCE_EVIDENCE=' in text:
                prefix, data = text.split('\nSOURCE_EVIDENCE=', 1)
                evidence = json.loads(data)
                evidence.pop('source_width_brackets', None)
                block['text'] = prefix+'\nSOURCE_EVIDENCE='+json.dumps(evidence, ensure_ascii=False, separators=(',', ':'))
        data = {gid: dict(self.case['ledger'][gid], source_tracks=self.case['tracks'][gid]) for gid in required}
        content.append(dict(type='input_text', text=GUIDE+'\nGENERATION_LAYOUT_EVIDENCE='+json.dumps(data, ensure_ascii=False, separators=(',', ':'))))
        content.append(dict(type='input_text', text='Return exactly one top-level groups object containing all required sibling keys: '
                            + ', '.join(required)+'. Each key must occur inside groups exactly once. Complete every group before closing the groups object.'))
        with self.slots:
            return self.client.call(tag, body, images)


def direct(client, folder, page, index, body, images, ids):
    for attempt in (1, 2):
        text, _ = client.call(f'p{page}-html-batch{index}-v{attempt}', body, images)
        (folder/f'batch-{index}-v{attempt}.txt').write_text(text)
        value, error = validate(text, ids)
        save(folder/f'batch-{index}-v{attempt}.VALIDATION.json', dict(valid=not error, error=error))
        if value is not None:
            return value, attempt
        body['input'][0]['content'].append(dict(type='input_text', text='One structural correction. Fix this validation error: '
                                              +error+'\nPrevious output:\n'+text))
    raise TerminalBatch('DIRECT_CORRECTION_EXHAUSTED')


def prepare(evidence, output, models):
    prior = ROOT/'outputs/html-paper-v1-matched-deepseek-32k-10-dev-20261109/PROTOCOL.json'
    old = read(prior)
    verify_release(old['release_manifest'], old['release_sha256'])
    bindings = read(evidence/'BINDINGS.json')
    assert all(sha(f) == h for f, h in bindings.items())
    for path in (Path(__file__).resolve(), Path(__file__).with_name('source_flow_replay_v7.py'), prior):
        bindings[str(path)] = sha(path)
    cases = read(evidence/'SOURCES.json')
    output.mkdir(exist_ok=False)
    save(output/'PROTOCOL.json', dict(status='authorized_prepared', authorization_reference='User requested generation-stage optimization of columns, typography and grouping boundaries on the fixed development pages, with previously authorized paid calls.',
        pages=list(cases), models=models, sources=str(evidence/'SOURCES.json'), input_bindings=bindings,
        release_manifest=old['release_manifest'], release_sha256=old['release_sha256'],
        wire_max_tokens={m:32768 if m=='deepseek-v4.1-flash' else 16384 for m in models},
        physical_cap_per_page={p:2*((len(c['entry']['preflight']['groups'])+LOCAL_BATCH-1)//LOCAL_BATCH) for p,c in cases.items()},
        comparison='Both arms receive the reconciled ownership, same crops, source OCR/plan, track evidence and HTML font measurements. Raw DSL is measured before post-generation feedback. Full reuses the same accepted DSL.'))


def run(output, node):
    path = output/'PROTOCOL.json'
    protocol = read(path)
    cases = read(protocol['sources'])
    digest = sha(path)
    slots = {m:BoundedSemaphore(3) for m in protocol['models']}
    emitter = HtmlEmitter(node)
    proxy = system_proxy()

    def one(model, page, arm):
        case = cases[page]
        entry = case['entry']
        groups = entry['preflight']['groups']
        shallow = read(case['shallow'])
        image, _ = load_srgb(Path(entry['receipt']['reference']), assume_untagged_srgb=True)
        backdrop = surface(image, groups)
        paint = dict(closed=backdrop, planes=[] if backdrop else planes(image, groups),
                     surround=surround_color(image) if backdrop else None)
        folder = output/model/arm/f'page-{page}'
        folder.mkdir(parents=True)
        cap = protocol['physical_cap_per_page'][page]
        result = dict(status='not_run')
        with (folder/'process.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if model == 'deepseek-v4.1-flash':
                raw = ExtendedPinnedLegacy(folder)
                raw.cap = cap
            elif model.startswith('gpt-'):
                raw = OfficialClient(folder, model, cap, proxy)
            else:
                raw = LegacyClient(folder, model, cap)
            scoped = ScopedClient(raw, lock, path, digest, protocol, model, 'full')
            client = PlanningClient(scoped, case, slots[model])
            try:
                local, html_groups, attempts = [], {}, []
                for index, start in enumerate(range(0, len(groups), LOCAL_BATCH), 1):
                    chunk = groups[start:start+LOCAL_BATCH]
                    ids = {g['id'] for g in chunk}
                    sub = dict(shallow, groups=[g for g in shallow['groups'] if g['id'] in ids])
                    images = [('source viewport', Path(entry['receipt']['reference']))]+[
                        (g['id']+' canonical crop', Path(case['crops'][g['id']])) for g in chunk]
                    if arm == 'raw':
                        value, meta = stage(client, folder, page, 'local', index, entry, chunk, images,
                                            sub, model=model, source_advances=read(case['source_advances']))
                        local.extend(value['locals'])
                        attempts.append(meta['attempt'])
                    else:
                        body, bindings = request(model, 'local', entry, chunk, images, sub,
                                                 source_advances=read(case['source_advances']))
                        archived = dict(model=model, prompt=[b['text'] for b in body['input'][0]['content'] if b['type']=='input_text'], images=bindings)
                        archived['prompt'].append('Source track table\n'+json.dumps({k:case['tracks'][k] for k in ids}))
                        body, bindings, wanted = build_request(archived)
                        value, attempt = direct(client, folder, page, index, body, bindings, wanted)
                        html_groups.update(value)
                        attempts.append(attempt)
                if arm == 'direct_groups':
                    html, changes = direct_compose(shallow, html_groups, entry, paint, image)
                    result = dict(status='rendered', ssim=render(folder, html, entry, node), folder=str(folder), paint=changes)
                else:
                    initial = emitter(folder/'rendered', shallow, dict(locals=local), entry)
                    result = dsl_emit(folder, initial, entry, paint, image, node, False)
                    result['initial_folder'] = str(initial)
                result['attempts'] = attempts
            except (StopRun, TerminalBatch, ValueError, AssertionError, KeyError, subprocess.SubprocessError) as exc:
                result = dict(status='failed', reason=str(exc))
            finally:
                save(folder/'RESULT.json', result)
                scoped.close()
                print(model, page, arm, result['status'], result.get('reason', ''), flush=True)
        if arm == 'raw':
            dest = output/model/'full'/f'page-{page}'
            dest.mkdir(parents=True)
            complete = dict(status='blocked', reason=result.get('reason'))
            if result['status'] == 'rendered':
                try:
                    shared = full_one(dest/'mobile-feedback', Path(result['initial_folder']), entry, node)
                    final, history = feedback(Path(shared['folder']), dest/'source-feedback', entry, image, emitter)
                    complete = dsl_emit(dest, final, entry, paint, image, node, True)
                    complete.update(history=history, shared_feedback=shared['history'])
                except (ValueError, AssertionError, KeyError, subprocess.SubprocessError) as exc:
                    complete = dict(status='failed', reason=str(exc))
            save(dest/'RESULT.json', complete)
            print(model, page, 'full', complete['status'], complete.get('reason', ''), flush=True)

    with ThreadPoolExecutor(max_workers=18) as pool:
        jobs = [pool.submit(one, model, page, arm) for page in protocol['pages'] for model in protocol['models'] for arm in ('direct_groups', 'raw')]
        for job in as_completed(jobs):
            job.result()
    summaries = {}
    for model in protocol['models']:
        rows = []
        for page in protocol['pages']:
            row = dict(page=page)
            for arm in ('direct_groups', 'raw', 'full'):
                folder = output/model/arm/f'page-{page}'
                row[arm] = read(folder/'RESULT.json')
                row[arm]['usage'] = request_counts(folder/'requests.jsonl')
            rows.append(row)
        summaries[model] = dict(cells=rows, raw_vs_direct=paired(rows, 'raw', 'direct_groups'),
                                full_vs_direct=paired(rows, 'full', 'direct_groups'), full_vs_raw=paired(rows, 'full', 'raw'))
    save(output/'SUMMARY.json', summaries)
    print({m:{k:v for k,v in s.items() if k!='cells'} for m,s in summaries.items()}, flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('evidence', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('node')
    parser.add_argument('--models', nargs='+', default=['deepseek-v4.1-flash', 'glm-5.3-flash', 'gpt-5.6-luna'])
    args = parser.parse_args()
    prepare(args.evidence.resolve(), args.output.resolve(), args.models)
    run(args.output.resolve(), args.node)
