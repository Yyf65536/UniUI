"""Paired pilot of source rectangle and track guidance in the shared local stage."""
import argparse
import fcntl
import json
from pathlib import Path
import subprocess

from PIL import Image

from paper_pipeline_v1.clients import LegacyClient, OfficialClient, ScopedClient, verify_release
from paper_pipeline_v1.stage import stage
from paper_source_rectangles_v1 import for_group, observe
from viewport_v3_live.client import StopRun, TerminalBatch
from viewport_v4.common import ROOT, read, save, sha
from viewport_v8.probe import system_proxy

from .feedback import HtmlEmitter, compare
from .layout_patch_pilot import INPUT, MODELS

TARGETS = {'360': ['g03'], '69': ['g01', 'g03'], '6': ['g01', 'g04']}
BASE = ROOT/'outputs/html-paper-v1-optimized-dev5-20261109'
PATCHES = ROOT/'outputs/html-paper-v1-model-patches-dev-20261109/SUMMARY.json'
GUIDANCE = """LOCAL TRACK AND SURFACE PLANNING. Before emitting the same local DSL, reconcile the source crop, OCR boxes and solid-region evidence below. Plan source layout at container level first. Use a common repeated-row skeleton only when it fits the source. A card with two distinct horizontal surfaces needs a header and body inside its container. Derive row heights and inter-row gaps from the source vertical edges rather than repeating guessed spacings. Preserve the sequence of existing labels, actions and rows. Paint a confidently matched surface on its owning container using backgroundColor and use borders where visible. A low flat-color fraction indicates a possible enclosing perimeter, not an instruction to fill over other content. A surface crossing ownership boundaries is context only: preserve the existing region boundary and represent only its visible supported part. Do not duplicate it across siblings or paint the entire region from a single palette entry. For a heading spanning tracks, use a full-width row above the columns when the shallow root permits it, or group the heading with the actual main column. Budget each column from the widest source single-line label plus padding, and avoid fixed text heights. Use cropped evidence for typography and relative coordinates. Reconcile root cross-axis alignment separately from main-axis alignment. Maintain ordinary nested flex. Do not use per-leaf absolute coordinates, invented assets, font shrink, content deletion, or new schema fields. Keep every semantic group and its source ownership frame. Return exactly the original local DSL schema.
SOURCE_RECTANGULAR_SURFACES="""


class GuidedClient:
    def __init__(self, client, evidence):
        self.client, self.evidence = client, evidence

    def call(self, tag, body, images):
        body['input'][0]['content'].append({'type': 'input_text', 'text': GUIDANCE + json.dumps(self.evidence)})
        return self.client.call(tag, body, images)


def prepare(output):
    output.mkdir(exist_ok=False)
    old = read(INPUT/'PROTOCOL.json')
    verify_release(old['release_manifest'], old['release_sha256'])
    sources = read(INPUT/'SOURCES.json')
    surfaces = read(ROOT/'outputs/html-paper-v1-source-surfaces-v2-dev5-20261109/RESULTS.json')
    cases = {(row['model'], row['page']): row['after']['folder'] for row in surfaces}
    for patch in read(PATCHES)['attempts']:
        if patch['status'] == 'accepted':
            cases[(patch['model'], patch['page'])] = patch['after']['folder']
    files = [INPUT/'SOURCES.json', Path(__file__).resolve(), ROOT/'research/paper_source_rectangles_v1.py',
             ROOT/'renderers/html-layout-render.js', Path(__file__).with_name('feedback.py'),
             Path(__file__).with_name('compiler.py')]
    entries = {}
    for page, ids in TARGETS.items():
        item = sources[page]
        source = Path(item['entry']['receipt']['reference'])
        files.extend((source, Path(item['evidence']), Path(item['entry']['review']['ocr_path'])))
        with Image.open(source) as image:
            rectangles = observe(image)
        pre = item['entry']['preflight']
        evidence = {group['id']: for_group(rectangles, group) for group in pre['groups'] if group['id'] in ids}
        path = output/f'evidence-{page}.json'
        save(path, evidence)
        files.append(path)
        for model in MODELS:
            folder = Path(cases[(model, page)])
            files.extend(folder/f'{name}.json' for name in ('shallow', 'local', 'STRONG_GATE'))
            files.extend(folder/'render'/f'GeneratedScreen.{ext}' for ext in ('json', 'png'))
        entries[page] = dict(evidence=str(path), baseline={m: cases[m, page] for m in MODELS})
    save(output/'PROTOCOL.json', dict(
        status='authorized_prepared', authorization_reference='User asked to continue optimizing on the fixed pilot and previously authorized new calls.',
        targets=TARGETS, pages=list(TARGETS), models=MODELS, cells=entries,
        physical_cap_per_model=8, total_physical_cap=16, max_logical_per_cell=2,
        release_manifest=old['release_manifest'], release_sha256=old['release_sha256'],
        input_bindings={str(f):sha(f) for f in files},
        scope='Experimental local evidence prompt with preserved shallow DSL and untouched groups. All schema-valid candidates reported. No image-score-based selection.'))


def one(client, protocol, sources, model, page, dest, emit):
    item = protocol['cells'][page]
    original = Path(item['baseline'][model])
    entry = sources[page]['entry']
    source = Path(entry['receipt']['reference'])
    before = compare(original, entry)
    result = dict(status='not_run', before=before)
    dest.mkdir()
    try:
        target = protocol['targets'][page]
        groups = [g for g in entry['preflight']['groups'] if g['id'] in target]
        shallow = read(original/'shallow.json')
        sub = dict(shallow, groups=[g for g in shallow['groups'] if g['id'] in target])
        images = [('source viewport', source)]
        with Image.open(source) as image:
            for group in groups:
                box = group['box']
                crop = dest/f'{group["id"]}.png'
                image.crop(box).save(crop)
                images.append((group['id']+' canonical crop', crop))
        guided = GuidedClient(client, read(item['evidence']))
        local, meta = stage(guided, dest, page, 'local', 1, entry, groups, images, sub,
                            model=model, source_advances=read(sources[page]['evidence']))
        replacements = {item['group_id']: item for item in local['locals']}
        initial = read(original/'local.json')
        proposed = dict(locals=[replacements.get(item['group_id'], item) for item in initial['locals']])
        candidate = emit(dest/'candidate', shallow, proposed, entry)
        result.update(status='rendered', structural_attempt=meta['attempt'], after=compare(candidate, entry))
    except TerminalBatch as error:
        result.update(status='generation_failed', reason=str(error))
    except StopRun as error:
        result.update(status='provider_stop', reason=str(error))
    except (ValueError, KeyError, AssertionError, subprocess.SubprocessError) as error:
        result.update(status='candidate_failed', reason=str(error))
    finally:
        save(dest/'RESULT.json', result)
    return result


def run(output, model, node, protocol_sha):
    path = output/'PROTOCOL.json'
    protocol = read(path)
    assert sha(path) == protocol_sha and protocol['targets'] == TARGETS
    assert protocol['status']=='authorized_prepared' and model in protocol['models']
    assert all(sha(f)==digest for f,digest in protocol['input_bindings'].items())
    dest = output/model
    dest.mkdir()
    with (dest/'process.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        raw = (OfficialClient(dest, model, 8, system_proxy()) if model == MODELS[0]
               else LegacyClient(dest, model, 8))
        client = ScopedClient(raw, lock, path, protocol_sha, protocol, model, 'full')
        try:
            for page in TARGETS:
                print(model, page, 'generating', flush=True)
                result = one(client, protocol, read(INPUT/'SOURCES.json'), model, page,
                             dest/f'page-{page}', HtmlEmitter(node))
                print(model, page, result['status'], flush=True)
                if result['status']=='provider_stop':
                    break
        finally:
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
