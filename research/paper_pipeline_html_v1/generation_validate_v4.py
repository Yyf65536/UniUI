"""Use an unused local correction slot for measured generation constraints.

The paired v2 first attempts are immutable inputs. No output style is patched by
this module, and no image-quality score selects a candidate. Both arms receive
the same diagnostic algorithm and at most one correction per original batch.
"""
import argparse
import base64
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from copy import deepcopy
import fcntl
import json
from pathlib import Path
from threading import BoundedSemaphore

from PIL import Image
from paper_pipeline_v1.clients import OfficialClient, LegacyClient, ScopedClient
from paper_pipeline_v1.stage import validate_response
from paper_pipeline_v1.policy import LOCAL_BATCH
from paper_source_rectangles_v1 import observe
from run_blind_eval_twenty import recognize
from viewport_v4.common import ROOT, read, save, sha
from viewport_v4.live import ocr_evidence
from viewport_v8.probe import system_proxy
from viewport_v8.source_layout import norm
from uniui.fullpage_metrics import load_srgb
from . import generation_v2 as base


GUIDE = '''Generation constraint correction, within the original second-slot budget.
The previous payload is structurally accepted, but its preview has source-supported layout deviations listed below. Regenerate ALL requested groups, preserving every visible text and control, with corrected initial column allocation, font sizes/weights, internal row heights, and group-local offsets. Keep the original schema and semantic hierarchy. Do not emit a plan, patch, prose, or an incomplete group list.
The appended preview is your current generated page, not the reference. Compare it with the original source and crops. All diagnostic boxes are viewport [left,top,right,bottom]; subtract the group's ownership origin when using local geometry. Fix the ancestor track/padding that causes a shared displacement rather than positioning each letter. An aside may begin halfway down a group: keep preceding paragraphs full-width and make a nested split only at that source height. Use source surface boundaries to preserve repeated card widths, row heights, fills and inter-card gaps. Keep single-line source text on one line using a joint font/width decision, without clipping, dropping text or hiding overflow.
Use the measured differences as evidence, not exact font labels. OCR can be imperfect. Preserve the reference's layout and source-supported text. No quality score is provided or used for acceptance.
'''


def diagnostics(case, screenshot, cache):
    cache.mkdir(parents=True, exist_ok=True)
    observed, binding = recognize(screenshot, cache, ROOT/'.local/evaluation-vision-ocr-v1')
    pred = defaultdict(list)
    for row in observed['observations']:
        pred[norm(row['text'])].append(row)
    output_rects = observe(Image.open(screenshot).convert('RGB'))
    evidence = ocr_evidence(case['entry'])
    result = {}
    for group in case['entry']['preflight']['groups']:
        gid, frame = group['id'], group['box']
        records = []
        source_keys = defaultdict(list)
        for row in evidence[gid]:
            source_keys[norm(row['text'])].append(row)
        for key, rows in source_keys.items():
            if len(rows) != 1 or len(pred[key]) != 1 or len(key) < 4:
                continue
            row, rendered = rows[0], pred[key][0]
            x, y, w, h = rendered['box']
            a, b = row['canonical_box'], [x, y, x+w, y+h]
            error = max(abs((a[i]+a[i+2]-b[i]-b[i+2])/2) for i in (0, 1))
            width_ratio = w/(a[2]-a[0])
            if error > 8 or len(key) >= 12 and abs(width_ratio-1) > .15:
                records.append(dict(kind='text_position_or_width', text=row['text'], source_xyxy=a,
                    preview_xyxy=b, center_error=error, width_ratio=width_ratio))
        def rects(items):
            table = defaultdict(list)
            for r in items:
                a = r['box']; cx, cy = (a[0]+a[2])/2, (a[1]+a[3])/2
                if r['color'] != '#ffffff' and r['flat_color_fraction'] >= .8 and a[2]-a[0] >= 20 and a[3]-a[1] >= 8 and frame[0] <= cx < frame[2] and frame[1] <= cy < frame[3]:
                    table[r['color']].append(a)
            return table
        src, out = rects(case['source_rectangles']), rects(output_rects)
        for color, boxes in src.items():
            if len(boxes) != len(out[color]):
                continue
            key = lambda b: (round(b[1]/4), b[0])
            for a, b in zip(sorted(boxes, key=key), sorted(out[color], key=key)):
                error = max(abs(x-y) for x, y in zip(a, b))
                if error > 8:
                    records.append(dict(kind='surface_boundary', color=color, source_xyxy=a, preview_xyxy=b, center_error=error))
        result[gid] = sorted(records, key=lambda r: -r['center_error'])[:12]
    return dict(groups=result, ocr_binding=binding, screenshot_sha256=sha(screenshot),
                selection='Fixed geometry thresholds; no SSIM/LPIPS or best-of candidate selection.')


def correction_request(archived, previous, errors, screenshot):
    prompts = archived['prompt']
    schema_text = next(p.split('JSON SCHEMA:\n', 1)[1] for p in reversed(prompts) if 'JSON SCHEMA:\n' in p)
    content = [dict(type='input_text', text=p) for p in prompts if 'JSON SCHEMA:\n' not in p]
    bindings = deepcopy(archived['images'])
    bindings.append(dict(label='current generated preview', path=str(screenshot), sha256=sha(screenshot)))
    for item in bindings:
        path = Path(item['path'])
        assert sha(path) == item['sha256']
        content.extend([dict(type='input_text', text=item['label']), dict(type='input_image', detail='high',
             image_url='data:image/png;base64,'+base64.b64encode(path.read_bytes()).decode())])
    content.append(dict(type='input_text', text=GUIDE+'\nPREVIOUS_PAYLOAD='+previous+
                        '\nSOURCE_CONSTRAINT_DEVIATIONS='+json.dumps(errors, ensure_ascii=False, separators=(',', ':'))))
    return dict(model=archived['model'], input=[dict(role='user', content=content)], reasoning=dict(effort='low'),
                max_output_tokens=16384, store=False,
                text=dict(format=dict(type='json_schema', name='generation_constraint_correction', strict=True, schema=json.loads(schema_text)))), bindings


def run(previous, output, node, models=None, pages=None):
    old = read(previous/'PROTOCOL.json')
    assert all(sha(f) == h for f, h in old['input_bindings'].items())
    protocol = deepcopy(old)
    protocol['models'] = models or old['models']
    protocol['pages'] = pages or old['pages']
    assert set(protocol['models']) <= set(old['models']) and set(protocol['pages']) <= set(old['pages'])
    inputs = [Path(__file__).resolve(), previous/'PROTOCOL.json']
    for model in protocol['models']:
        for page in protocol['pages']:
            for arm in ('direct_groups', 'raw', 'full'):
                file = previous/model/arm/f'page-{page}'/'RESULT.json'
                assert file.exists(), 'WAIT_FOR_INITIAL_CELL:'+str(file)
                inputs.append(file)
                result = read(file)
                if result['status'] == 'rendered':
                    inputs.extend([Path(result['folder'])/'render/GeneratedScreen.png',
                                   Path(result['folder'])/'render/GeneratedScreen.json'])
                if arm != 'full':
                    inputs.extend(file.parent.glob('calls/*.json'))
                    inputs.extend(file.parent.glob('batch-*.txt'))
                    inputs.extend(file.parent.glob('local-*/*.json'))
                    inputs.extend(file.parent.glob('local-*/*.txt'))
                    inputs.append(file.parent/'requests.jsonl')
    protocol['input_bindings'].update({str(f): sha(f) for f in inputs})
    protocol['generation_revision'] = 'Reuse exact v2 first generation; spend unused second batch slot on source geometry validation correction. Same diagnostic rules and slots for Direct and DSL. No score selection or style patching. Structurally invalid corrections retain accepted initial payload and are reported.'
    protocol['initial_run'] = str(previous)
    output.mkdir(exist_ok=False)
    path = output/'PROTOCOL.json'; save(path, protocol); digest = sha(path)
    cases = read(old['sources']); slots = {m: BoundedSemaphore(3) for m in protocol['models']}
    emitter, proxy = base.HtmlEmitter(node), system_proxy()

    def one(model, page, arm):
        case = cases[page]; entry = case['entry']; groups = entry['preflight']['groups']
        src = previous/model/arm/f'page-{page}'; folder = output/model/arm/f'page-{page}'
        folder.mkdir(parents=True)
        initial = read(src/'RESULT.json'); result = deepcopy(initial)
        if initial['status'] != 'rendered':
            save(folder/'RESULT.json', result)
            if arm == 'raw':
                dest = output/model/'full'/f'page-{page}'; dest.mkdir(parents=True)
                save(dest/'RESULT.json', read(previous/model/'full'/f'page-{page}'/'RESULT.json'))
            return
        events = [json.loads(line) for line in (src/'requests.jsonl').read_text().splitlines()]
        started = [e for e in events if e['event'] == 'started']
        screenshot = Path(initial['folder'])/'render/GeneratedScreen.png'
        diag = diagnostics(case, screenshot, folder/'ocr'); save(folder/'GENERATION_CONSTRAINTS.json', diag)
        remaining = old['physical_cap_per_page'][page]-len(started)
        shallow = read(case['shallow']); local = []; html_groups = {}; changed = False; history = []
        image, _ = load_srgb(Path(entry['receipt']['reference']), assume_untagged_srgb=True)
        backdrop = base.surface(image, groups)
        paint = dict(closed=backdrop, planes=[] if backdrop else base.planes(image, groups), surround=base.surround_color(image) if backdrop else None)
        with (folder/'process.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            raw = None
            if remaining:
                if model == 'deepseek-v4.1-flash':
                    raw = base.ExtendedPinnedLegacy(folder); raw.cap = remaining
                elif model.startswith('gpt-'):
                    raw = OfficialClient(folder, model, remaining, proxy)
                else:
                    raw = LegacyClient(folder, model, remaining)
            client = ScopedClient(raw, lock, path, digest, protocol, model, 'full') if raw else None
            try:
                for index, start in enumerate(range(0, len(groups), LOCAL_BATCH), 1):
                    chunk = groups[start:start+LOCAL_BATCH]; ids = [g['id'] for g in chunk]
                    sub = dict(shallow, groups=[g for g in shallow['groups'] if g['id'] in ids])
                    prefix = f'p{page}-'+(f'local{index}' if arm == 'raw' else f'html-batch{index}')+'-v'
                    used = [e for e in started if e['stage'].startswith(prefix)]
                    if arm == 'raw':
                        accepted = read(src/f'local-{index:02d}'/'ACCEPTED.json')
                        value = accepted['canonical']; attempt = accepted['attempt']
                        text = (src/f'local-{index:02d}'/f'v{attempt}.txt').read_text()
                    else:
                        attempt = initial['attempts'][index-1]
                        text = (src/f'batch-{index}-v{attempt}.txt').read_text()
                        value, error = base.validate(text, ids); assert value is not None, error
                    errors = {gid: diag['groups'][gid] for gid in ids if diag['groups'][gid]}
                    record = dict(batch=index, original_calls=len(used), corrected=False,
                                  constraint_count=sum(map(len, errors.values())), eligible=len(used) == 1)
                    if errors and len(used) == 1:
                        archive = read(used[0]['request_file'])
                        body, bindings = correction_request(archive, text, errors, screenshot)
                        try:
                            with slots[model]:
                                new_text, _ = client.call(prefix+'2', body, bindings)
                            (folder/f'batch-{index}.txt').write_text(new_text)
                            if arm == 'raw':
                                _, validation = validate_response(new_text, 'local', entry, chunk, sub)
                                candidate = validation['canonical'] if validation['pipeline_valid'] else None
                                error = validation['issues']
                            else:
                                candidate, error = base.validate(new_text, ids)
                            record.update(valid=candidate is not None, errors=error)
                            if candidate is not None:
                                value = candidate; changed = True; record['corrected'] = True
                        except (base.StopRun, base.TerminalBatch) as exc:
                            record.update(valid=False, error=str(exc))
                    if arm == 'raw': local.extend(value['locals'])
                    else: html_groups.update(value)
                    history.append(record)
            finally:
                if client: client.close()
        if changed:
            if arm == 'raw':
                initial_folder = emitter(folder/'rendered', shallow, dict(locals=local), entry)
                result = base.dsl_emit(folder, initial_folder, entry, paint, image, node, False)
                result['initial_folder'] = str(initial_folder)
            else:
                html, changes = base.direct_compose(shallow, html_groups, entry, paint, image)
                result = dict(status='rendered', ssim=base.render(folder, html, entry, node), folder=str(folder), paint=changes)
        result.update(generation_corrections=history, original_calls=len(started), new_calls=sum(e['event']=='started' for e in raw.events()) if raw else 0)
        assert result['original_calls']+result['new_calls'] <= old['physical_cap_per_page'][page]
        save(folder/'RESULT.json', result)
        if arm == 'raw':
            dest = output/model/'full'/f'page-{page}'; dest.mkdir(parents=True)
            if changed:
                shared = base.full_one(dest/'mobile-feedback', Path(result['initial_folder']), entry, node)
                final, history = base.feedback(Path(shared['folder']), dest/'source-feedback', entry, image, emitter)
                complete = base.dsl_emit(dest, final, entry, paint, image, node, True)
                complete.update(history=history, shared_feedback=shared['history'])
            else:
                complete = read(previous/model/'full'/f'page-{page}'/'RESULT.json')
            save(dest/'RESULT.json', complete)
        print(model, page, arm, result['status'], result.get('ssim'), result['new_calls'], flush=True)

    with ThreadPoolExecutor(max_workers=18) as pool:
        jobs = [pool.submit(one, m, p, a) for p in protocol['pages'] for m in protocol['models'] for a in ('direct_groups', 'raw')]
        for job in as_completed(jobs): job.result()
    summary = {}
    for model in protocol['models']:
        rows = [dict(page=p, **{a: read(output/model/a/f'page-{p}'/'RESULT.json') for a in ('direct_groups', 'raw', 'full')}) for p in protocol['pages']]
        summary[model] = dict(cells=rows, raw_vs_direct=base.paired(rows, 'raw', 'direct_groups'),
                             full_vs_direct=base.paired(rows, 'full', 'direct_groups'), full_vs_raw=base.paired(rows, 'full', 'raw'))
    save(output/'SUMMARY.json', summary)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('previous', type=Path); parser.add_argument('output', type=Path); parser.add_argument('node')
    parser.add_argument('--models', nargs='+'); parser.add_argument('--pages', nargs='+')
    a = parser.parse_args()
    run(a.previous.resolve(), a.output.resolve(), a.node, a.models, a.pages)
