"""Source-bound HTML development pilot using the frozen Mobile v1 generation."""
import argparse
import fcntl
import subprocess
from pathlib import Path

from PIL import Image

from paper_pipeline_v1.clients import OfficialClient, LegacyClient, ScopedClient, verify_release
from paper_pipeline_v1.pipeline import generate_page
from paper_pipeline_v1.policy import MAX_OUTPUT_TOKENS, LOCAL_BATCH
from uniui.fullpage_metrics import fullframe_ssim
from viewport_v2.dsl import groups_native
from viewport_v3_live.client import StopRun, TerminalBatch
from viewport_v4.common import ROOT, read, save, sha
from viewport_v4.topology import adapt
from viewport_v8.probe import system_proxy
from viewport_v8 import source_advance_evidence_v3 as advances

from .compiler import compile_html

PAGES = {
    '6': 'reference entry with tabular details and vertical sections',
    '69': 'directory with main content and right sidebar',
    '340': 'email signup and action controls',
    '360': 'forum thread with repeated rows',
    '1492': 'documentation with banner, left sidebar and dense article',
}
MODELS = ('gpt-5.6-luna', 'glm-5.3-flash')


def prepare(root, node):
    data = ROOT.parent / 'web_datasets'
    inputs = {}
    bindings = {}
    for page in PAGES:
        source = (data / 'd2c' / f'{page}.png').resolve()
        grouping = data / 'group' / f'{page}.json'
        uied = data / 'uied' / f'{page}.json'
        vision = root / f'vision-{page}.json'
        reference = data / 'd2c' / f'{page}.html'
        original = read(vision)
        with Image.open(source) as image:
            canvas = list(image.size)
        assert original['source_sha256'] == sha(source) and original['source_size'] == canvas
        groups = groups_native(read(grouping), canvas, canvas)
        preflight = adapt(dict(groups=groups, canvas=canvas, native_size=canvas, valid=True), {})
        texts = []
        for row in original['observations']:
            x, y, w, h = row['box']
            if w > 0 and h > 0:
                texts.append(dict(id=len(texts)+1, content=row['text'], column_min=max(0, x),
                                  row_min=max(0, y), column_max=min(canvas[0], x+w),
                                  row_max=min(canvas[1], y+h)))
        ocr = root / f'ocr-{page}.json'
        save(ocr, {'texts': texts})
        receipt = dict(page=page, source=str(source), reference=str(source),
                       reference_sha256=sha(source), native_content=str(source),
                       native_content_sha256=sha(source), canvas=canvas, native_size=canvas,
                       transform={'scale_xy': [1, 1]}, policy='web_full_source_at_native_pixels',
                       generated_output_used=False)
        entry = dict(receipt=receipt, preflight=preflight, review=dict(
            ocr_path=str(ocr), ocr_sha256=sha(ocr), source_only=True,
            score_consulted=False, model_output_consulted=False))
        tasks, measured = (root / f'{prefix}-{page}.json' for prefix in ('tasks', 'measured'))
        save(tasks, advances.inputs(entry))
        subprocess.run([node, str(ROOT/'research/viewport_v8/measure_text_advance_v1.cjs'),
                        str(tasks), str(measured)], check=True, timeout=120)
        measures = read(measured)
        evidence = advances.assemble(entry, measures['rows'], measures['browser_version'])
        advances.validated_chunk(entry, groups, evidence)
        evidence_path = root / f'evidence-{page}.json'
        save(evidence_path, evidence)
        inputs[page] = dict(entry=entry, evidence=str(evidence_path), reference_html=str(reference))
        for path in (source, grouping, uied, vision, ocr, evidence_path, reference):
            bindings[str(path)] = sha(path)

    sources = root / 'SOURCES.json'
    save(sources, inputs)
    bindings[str(sources)] = sha(sources)
    freeze = ROOT / 'outputs/paper-pipeline-v1-freeze-20261107/METHOD_FREEZE.json'
    release_files = [Path(__file__).resolve(), Path(__file__).with_name('compiler.py').resolve(),
                     ROOT / 'renderers/html-render.js']
    for path in release_files:
        bindings[str(path)] = sha(path)
    stages = sum(1 + (len(row['entry']['preflight']['groups']) + LOCAL_BATCH-1)//LOCAL_BATCH
                 for row in inputs.values())
    cap = 2 * stages + 4
    protocol = dict(status='authorized_prepared', authorization_reference='User requested continued HTML work and testing on about five fixed old pages, 2026-11-09.',
                    pages=list(PAGES), layout_coverage=PAGES, models=MODELS, arms=['full'],
                    pilot_only=True, sdk_retries=0, max_output_tokens=MAX_OUTPUT_TOKENS,
                    per_model_physical_cap=cap, total_physical_cap=cap*len(MODELS),
                    input_bindings=bindings, release_manifest=str(freeze), release_sha256=sha(freeze),
                    viewport='native screenshot width and height, no crop or padding',
                    grouping='historical source-only grouping; source topology checked without overlays',
                    ui_detection='historical UIED bound for traceability; generation consumes grouping and fresh local OCR',
                    generation='Frozen Mobile v1, including source typography width hypotheses. RN output is a compatibility byproduct.',
                    feedback='No layout feedback or candidate selection in this initial pilot.')
    verify_release(freeze, protocol['release_sha256'])
    save(root / 'PROTOCOL.json', protocol)


def render_html(folder, entry, node):
    shallow, local = [read(folder / f'{name}.json') for name in ('shallow', 'local')]
    html, proof, dsl = compile_html(shallow, local, entry['preflight'])
    source = Path(entry['receipt']['reference'])
    output = folder / 'html'
    output.mkdir()
    (output / 'index.html').write_text(html, encoding='utf-8')
    save(output / 'compile-proof.json', proof)
    assert dsl == read(folder / 'unified-dsl.json')
    width, height = dsl['canvas']
    subprocess.run([node, str(ROOT/'renderers/html-render.js'), str(output/'index.html'),
                    '--output-dir', str(output/'render'), '--width', str(width),
                    '--height', str(height)], check=True, timeout=120)
    report = read(output / 'render/index.json')
    geometry = report['diagnostics']['dslGeometry']
    actual = [{key: row[key] for key in ('id', 'parent', 'group', 'kind')} for row in geometry]
    assert actual == proof['nodes'], 'DOM_DSL_HIERARCHY_MISMATCH'
    with Image.open(source) as original, Image.open(output/'render/index.png') as candidate:
        assert original.size == candidate.size == (width, height)
        metrics = fullframe_ssim(original.convert("RGB"), candidate.convert("RGB"))
    return dict(nodes=len(actual), text_nodes=sum(row['kind']=='text' for row in geometry),
                text_nodes_with_boxes=sum(row['kind']=='text' and bool(row['textBoxes']) for row in geometry),
                metrics=metrics, browser_errors=report['pageErrors']+report['consoleErrors'],
                failed_requests=report['failedRequests'])


def run(root, node, model, protocol_sha):
    path = root / 'PROTOCOL.json'
    protocol = read(path)
    if sha(path) != protocol_sha or model not in protocol['models'] or protocol['pages'] != list(PAGES):
        raise StopRun('PILOT_PROTOCOL_MISMATCH')
    if (protocol['status'] != 'authorized_prepared' or not protocol['authorization_reference']
            or protocol['total_physical_cap'] != protocol['per_model_physical_cap']*len(MODELS)):
        raise StopRun('PILOT_SCOPE_REQUIRED')
    for filename, expected in protocol['input_bindings'].items():
        if sha(filename) != expected:
            raise StopRun('PILOT_INPUT_DRIFT')
    sources = read(root/'SOURCES.json')
    destination = root / model
    destination.mkdir(exist_ok=False)
    lock = (destination/'process.lock').open('a')
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    results = {page: {'status': 'not_run'} for page in PAGES}
    cap = protocol['per_model_physical_cap']
    try:
        raw = (OfficialClient(destination, model, cap, system_proxy()) if model == MODELS[0]
               else LegacyClient(destination, model, cap))
        client = ScopedClient(raw, lock, path, protocol_sha, protocol, model, 'full')
    except BaseException:
        lock.close()
        save(destination/'RESULTS.json', results)
        raise
    try:
        for page, item in sources.items():
            entry = item['entry']
            folder = destination / f'page-{page}'
            print(model, page, 'generating', flush=True)
            try:
                generated = generate_page(client, model, page, entry, read(item['evidence']), folder)
            except TerminalBatch as error:
                results[page] = dict(status='generation_failed', reason=str(error))
            except StopRun as error:
                results[page] = dict(status='provider_stop', reason=str(error))
                break
            else:
                try:
                    evaluated = render_html(folder, entry, node)
                except (ValueError, AssertionError, subprocess.SubprocessError) as error:
                    results[page] = dict(status='html_compile_or_render_failed', reason=str(error))
                else:
                    results[page] = dict(status='rendered', generation=generated, **evaluated)
            print(model, page, results[page]['status'], flush=True)
            save(destination/'RESULTS.json', results)
    finally:
        save(destination/'RESULTS.json', results)
        client.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('node')
    parser.add_argument('--model', choices=MODELS)
    parser.add_argument('--protocol-sha')
    args = parser.parse_args()
    if args.model:
        run(args.root.resolve(), args.node, args.model, args.protocol_sha)
    else:
        prepare(args.root.resolve(), args.node)


if __name__ == '__main__':
    main()
