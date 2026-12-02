"""Source-only cohort preparation. This module has no API-client construction."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
import json
import subprocess

from PIL import Image
from viewport_v2.dsl import groups_native
from viewport_v4.common import ROOT, read, save, sha
from viewport_v4.topology import adapt
from viewport_v4.live import ocr_evidence
from viewport_v8 import source_advance_evidence_v3 as advances
from paper_pipeline_html_v1 import generation_evidence as evidence

OUT = ROOT / 'outputs/html50-deepseek-v1-20261111'
DATA = ROOT.parent / 'web_datasets'
NODE = '/Applications/ChatGPT.app/Contents/Resources/cua_node/bin/node'
MODEL = 'deepseek-v4.1-flash'


def freeze_cohort():
    OUT.mkdir(exist_ok=True)
    path = OUT / 'COHORT.json'
    if path.exists():
        cohort = read(path)
        assert cohort['models'] == [MODEL] and len(cohort['pages']) == 50
        return cohort
    images = sorted((p for p in (DATA/'d2c').glob('*.png') if p.stem.isdigit()), key=lambda p: int(p.stem))
    assert len(images) == 484
    old20 = read(ROOT/'outputs/html20-v6-inputs-20261110/COHORT.json')['pages']
    selected = []
    for index, source in enumerate(images[:50], 1):
        page = source.stem
        group, uied = DATA/'group'/f'{page}.json', DATA/'uied'/f'{page}.json'
        with Image.open(source) as im:
            canvas = list(im.size)
        assert group.is_file() and uied.is_file()
        selected.append(dict(index=index, page=page, source=str(source), source_sha256=sha(source),
            canvas=canvas, grouping=str(group), grouping_sha256=sha(group), uied=str(uied), uied_sha256=sha(uied),
            old20_overlap=page in old20, reference_html_consumed=False, adjacent_annotation_consumed=False))
    cohort = dict(created_utc=datetime.now(timezone.utc).isoformat(), status='frozen_before_new_calls',
        authorization='2026-11-11 user authorized DeepSeek experiments on the first50 old dataset screenshots; GPT paused; do not tune Direct or ablation prompts.',
        models=[MODEL], pages=[r['page'] for r in selected], selected=selected,
        selection='First50 integer-valued PNG stems sorted numerically from the existing484 images. No quality, group-count, aspect-ratio or annotation filter.',
        dataset=str(DATA/'d2c'), dataset_size=484, old20_overlap=[r['page'] for r in selected if r['old20_overlap']],
        scope='Expanded development/evaluation cohort, not an unseen holdout. Prior source exposure can extend beyond the old20.',
        pilot_pages=[r['page'] for r in selected[:3]], no_automatic_sample_replacement=True,
        original20_outputs_read_only=True, new_api_calls=0)
    save(path, cohort)
    return cohort


def source_one(row, binary):
    page = row['page']; folder = OUT/'inputs'/page; folder.mkdir(parents=True, exist_ok=True)
    done = folder/'PREPARED.json'
    if done.exists():
        prior = read(done)
        assert all(sha(f) == h for f, h in prior['bindings'].items())
        return prior
    source, grouping, uied = map(Path, (row['source'], row['grouping'], row['uied']))
    assert sha(source) == row['source_sha256'] and sha(grouping) == row['grouping_sha256'] and sha(uied) == row['uied_sha256']
    vision = folder/'vision.json'
    if not vision.exists():
        subprocess.run([str(binary), str(source), str(vision)], check=True, capture_output=True, timeout=180)
    obs = read(vision); canvas = obs['source_size']
    assert obs['source_sha256'] == row['source_sha256'] and canvas == row['canvas']
    native = [{key: r[key] for key in ['id', 'text', 'confidence', 'box']} for r in obs['observations']]
    raw = uied.read_text(); parsed = json.loads(raw)
    assert parsed['img_shape'][:2] == [canvas[1], canvas[0]]
    raw_input = dict(ocr_lines=native, uied_raw_text=raw, ocr_file=str(vision), ocr_sha256=sha(vision),
        uied_file=str(uied), uied_sha256=sha(uied), source_file=str(source), source_sha256=sha(source), canvas=canvas)
    save(folder/'RAW_INPUT.json', raw_input)
    texts = []
    for r in obs['observations']:
        x, y, w, h = r['box']
        if w > 0 and h > 0:
            texts.append(dict(id=len(texts)+1, content=r['text'], column_min=max(0,x), row_min=max(0,y),
                column_max=min(canvas[0],x+w), row_max=min(canvas[1],y+h)))
    ocr = folder/'ocr.json'; save(ocr, dict(texts=texts))
    receipt = dict(page=page, source=str(source), reference=str(source), reference_sha256=sha(source),
        canvas=canvas, native_size=canvas, transform=dict(scale_xy=[1,1]), policy='web_full_source_at_native_pixels',
        reference_html_consumed=False, generated_output_used=False)
    plain_entry = dict(receipt=receipt, review=dict(ocr_path=str(ocr), ocr_sha256=sha(ocr), source_only=True))
    bindings = {str(p):sha(p) for p in (source, grouping, uied, vision, ocr, folder/'RAW_INPUT.json')}
    try:
        pre = adapt(dict(groups=groups_native(read(grouping),canvas,canvas), canvas=canvas, native_size=canvas, valid=True), {})
        assert pre['valid'], 'SOURCE_TOPOLOGY_INVALID'
        entry = dict(plain_entry, preflight=pre)
        with Image.open(source) as im:
            rectangles = evidence.observe(im.convert('RGB'))
        entry, changes = evidence.reconcile(entry, rectangles)
        save(folder/'OWNERSHIP.json', dict(entry=entry, changes=changes))
        tasks, measured = folder/'advance_tasks.json', folder/'advance_measurements.json'
        save(tasks, advances.inputs(entry))
        if not measured.exists():
            subprocess.run([NODE, str(ROOT/'research/viewport_v8/measure_text_advance_v1.cjs'), str(tasks), str(measured)],
                check=True, capture_output=True, timeout=180)
        m = read(measured); ef = folder/'source_advances.json'
        save(ef, advances.assemble(entry, m['rows'], m['browser_version']))
        advances.validated_chunk(entry, entry['preflight']['groups'], read(ef))
        # A fixture is used only for offline contract/compiler tests, never as the live model plan.
        fixture = folder/'FIXTURE_SHALLOW.json'
        save(fixture, dict(schema='uniui-shallow-v2', background=dict(color='#ffffff'), groups=[
            dict(id=g['id'], component='SourceGroup'+str(i+1), role=g.get('name','source group'), layout='column')
            for i,g in enumerate(entry['preflight']['groups'])]))
        owned = {r['source_ocr_id'] for rows in ocr_evidence(entry).values() for r in rows}
        uncovered = [r['id'] for r in texts if r['id'] not in owned]
        for p in (folder/'OWNERSHIP.json', tasks, measured, ef, fixture): bindings[str(p)] = sha(p)
        result = dict(status='prepared', page=page, entry=entry, source_advances=str(ef), fixture_shallow=str(fixture),
            raw_input=str(folder/'RAW_INPUT.json'), source_ocr_rows=len(native), grouped_ocr_rows=len(owned),
            source_ocr_outside_group_scope=uncovered, source_group_count=len(pre['groups']), bindings=bindings)
    except (AssertionError, ValueError, KeyError, subprocess.SubprocessError) as error:
        result = dict(status='source_contract_failed', page=page, entry=plain_entry, raw_input=str(folder/'RAW_INPUT.json'),
            reason=type(error).__name__+':'+str(error), bindings=bindings)
    save(done, result)
    print('SOURCE',page,result['status'],result.get('source_group_count'),result.get('source_ocr_rows'),flush=True)
    return result


def prepare():
    cohort = freeze_cohort()
    binary = OUT/'source-ocr'
    if not binary.exists():
        subprocess.run(['swiftc', str(ROOT/'research/source_vision_ocr.swift'), '-o', str(binary)], check=True, capture_output=True)
    with ThreadPoolExecutor(max_workers=3) as pool:
        rows = list(pool.map(lambda r:source_one(r,binary),cohort['selected']))
    sources = {r['page']:dict(entry=r['entry'],source_advances=r['source_advances']) for r in rows if r['status']=='prepared'}
    plans = {r['page']:dict(shallow=r['fixture_shallow']) for r in rows if r['status']=='prepared'}
    save(OUT/'SOURCES.json',sources)
    save(OUT/'PROTOCOL.json',dict(status='offline_fixture_only_not_live_protocol',cases=plans))
    save(OUT/'RAW_INPUTS.json',{r['page']:read(r['raw_input']) for r in rows})
    dest = OUT/'fixture-generation-evidence'
    if not dest.exists():
        original_source, original_previous = evidence.SOURCE, evidence.PREVIOUS
        try:
            evidence.SOURCE = evidence.PREVIOUS = OUT
            evidence.prepare(dest,NODE)
        finally:
            evidence.SOURCE, evidence.PREVIOUS = original_source, original_previous
    # Keep the same eight family/weight hypotheses as the frozen v11 input.
    from html_generation_v5.prepare_fonts_v6 import run as extend_fonts
    bridge = OUT/'fixture-font-input'; bridge.mkdir(exist_ok=True)
    link=bridge/'generation-evidence'
    if not link.exists(): link.symlink_to(dest, target_is_directory=True)
    save(bridge/'COHORT.json',cohort)
    final=OUT/'fixture-inputs-v6'
    if not final.exists(): extend_fonts(bridge,final,NODE)
    save(OUT/'SOURCE_PREPARATION.json',dict(status='source_preparation_complete',pages=cohort['pages'],
        prepared=sum(r['status']=='prepared' for r in rows),failed=[r for r in rows if r['status']!='prepared'],
        summary=[{k:r.get(k) for k in ['page','status','source_group_count','source_ocr_rows','grouped_ocr_rows','source_ocr_outside_group_scope']} for r in rows],
        fixture_sources=str(final/'generation-evidence/SOURCES.json'),
        fixture_plans_not_live=True,reference_html_consumed=False,new_api_calls=0,models=[MODEL]))
    print('SOURCE_PREPARATION_DONE',len(rows),len(sources),flush=True)


if __name__ == '__main__': prepare()
