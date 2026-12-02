"""Reusable pipeline independent of study directories, page IDs and model family."""
import math
from pathlib import Path
from PIL import Image
from viewport_v4.common import save, read, sha
from viewport_v4.live import base
from viewport_v3.contracts import check_shallow
from viewport_v4.contracts import check_local
from viewport_v4.compiler import compose
from .compiler import compile_rn
from viewport_v8.source_layout import repair as orientation
from viewport_v8.divider_axis import repair as divider
from viewport_v8.divider_partition import repair as partition
from viewport_v8.feedback_v6 import replay
from viewport_v8.feedback_v5 import protected
from viewport_v8.source_advance_evidence_v3 import validated_chunk
from viewport_v8.interactive_ownership_v1 import diagnose
from viewport_v3.errors import parse_json
from viewport_v3_live.client import TerminalBatch
from paper_pipeline_v1_1.requests import direct_request
from paper_pipeline_v1_1.policy import model_policy, SHALLOW_BATCH, LOCAL_BATCH
from paper_pipeline_v1_1.stage import stage


def compile_checked(shallow, local, entry):
    base.check(check_shallow(shallow, entry['preflight']['groups']))
    base.check(check_local(local, shallow, entry['preflight']['groups']))
    unified = compose(shallow, local, entry['preflight'])
    code, proof = compile_rn(unified)
    return unified, code, proof


def generate_page(client, model, page, entry, evidence, destination):
    model_policy(model)
    groups = entry['preflight']['groups']
    validated_chunk(entry, groups, evidence)
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=False)
    crops = destination / 'crops'
    crops.mkdir()
    reference = Path(entry['receipt']['reference'])
    assert sha(reference) == entry['receipt']['reference_sha256']
    with Image.open(reference) as im:
        for group in groups:
            b = group['box']
            im.crop((math.floor(b[0]), math.floor(b[1]), math.ceil(b[2]), math.ceil(b[3]))).save(crops/(group['id']+'.png'))
    overview = [('canonical application viewport', reference)]
    shrows, history, background = [], [], None
    for i, chunk in enumerate(base.batches(groups, SHALLOW_BATCH), 1):
        value, meta = stage(client, destination, page, 'shallow', i, entry, chunk, overview,
                            background=background, model=model, source_advances=evidence)
        shrows += value['groups']
        background = value['background']
        history.append(meta)
    shallow = base.check(check_shallow(dict(schema='uniui-shallow-v2', background=background, groups=shrows), groups))
    save(destination/'shallow.json', shallow)
    locals_ = []
    for i, chunk in enumerate(base.batches(groups, LOCAL_BATCH), 1):
        ids = {g['id'] for g in chunk}
        sub = dict(shallow, groups=[g for g in shallow['groups'] if g['id'] in ids])
        images = overview + [(g['id']+' canonical crop', crops/(g['id']+'.png')) for g in chunk]
        value, meta = stage(client, destination, page, 'local', i, entry, chunk, images,
                            sub, model=model, source_advances=evidence)
        locals_ += value['locals']
        history.append(meta)
    local = {'locals': locals_}
    unified, code, proof = compile_checked(shallow, local, entry)
    for name, value in [('local', local), ('unified-dsl', unified), ('COMPILE_PROOF', proof),
                        ('INTERACTION_DIAGNOSTIC', diagnose(local))]:
        save(destination/(name+'.json'), value)
    (destination/'GeneratedScreen.tsx').write_text(code)
    result = dict(status='compiled_pending_render', model=model, page=page,
                  all_stages_first=all(s['attempt'] == 1 for s in history),
                  structural_corrections=sum(s['attempt'] == 2 for s in history),
                  stages=len(history), first_generation_evaluable=None)
    save(destination/'GENERATION_RESULT.json', result)
    return result


def generate_direct(client, model, page, entry, evidence, destination):
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=False)
    body, bindings = direct_request(model, entry, destination/'crops', source_advances=evidence)
    save(destination/'REQUEST_TEMPLATE.json', body)
    for attempt in (1, 2):
        text, _ = client.call(f'p{page}-direct-v{attempt}', body, bindings)
        (destination/f'v{attempt}.txt').write_text(text)
        value, errors = parse_json(text, 'direct_rn')
        valid = (not errors and isinstance(value, dict) and set(value) == {'tsx'}
                 and isinstance(value['tsx'], str) and bool(value['tsx'].strip()))
        save(destination/f'v{attempt}.VALIDATION.json', dict(valid=valid, parse_errors=errors,
             failure_phase=None if valid else 'direct_json_envelope'))
        if valid:
            (destination/'GeneratedScreen.tsx').write_text(value['tsx'])
            result = dict(status='generated_pending_execution_review', model=model, page=page,
                          all_stages_first=attempt == 1, structural_corrections=attempt-1,
                          first_generation_evaluable=None)
            save(destination/'GENERATION_RESULT.json', result)
            return result
        body['input'][0]['content'].append(dict(type='input_text', text=
            'Correct the JSON transport only. Return one nonempty tsx string field. Previous response: '+text))
    raise TerminalBatch('DIRECT_JSON_CORRECTION_EXHAUSTED')


def adapt(shallow, local, entry):
    s, l, a = orientation(shallow, local, entry)
    s, l, b = divider(s, l, entry)
    s, l, c = partition(s, l, entry)
    compile_checked(s, l, entry)
    return s, l, dict(source=a, divider=b, partition=c)


def postprocess(source, destination, entry, *, emit):
    """Source must have a capture/gate. Emit must strictly compile and recapture.

    All four outputs share one accepted DSL. No image metric is an argument.
    """
    source, destination = Path(source), Path(destination)
    destination.mkdir(parents=True, exist_ok=False)
    sh, local = read(source/'shallow.json'), read(source/'local.json')
    compile_checked(sh, local, entry)
    s, l, proof = adapt(sh, local, entry)
    save(destination/'ORIENTATION_PROOF.json', proof)
    oriented = source
    if s != sh or l != local:
        oriented = destination/'oriented'
        emit(oriented, s, l, entry)
        assert read(oriented/'shallow.json') == s and read(oriented/'local.json') == l
    results, cache = {}, {}
    for arm in ('full', 'minus_orientation', 'minus_feedback', 'raw'):
        frame = oriented if arm in ('full', 'minus_feedback') else source
        if arm in ('full', 'minus_orientation'):
            key = (sha(frame/'shallow.json'), sha(frame/'local.json'))
            if key not in cache:
                final, _ = replay(frame, destination/arm, entry, emit=emit)
                assert protected(read(final/'local.json')) == protected(read(frame/'local.json'))
                cache[key] = final
            frame = cache[key]
        results[arm] = frame
    save(destination/'ARM_BINDINGS.json', {a:dict(folder=str(p), shallow_sha256=sha(p/'shallow.json'),
                                                local_sha256=sha(p/'local.json')) for a,p in results.items()})
    return results
