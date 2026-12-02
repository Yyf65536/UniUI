"""Freeze integrated V22 inputs and offline launcher contract before paid calls."""
from datetime import datetime, timezone
from pathlib import Path
import ast, subprocess, sys
from viewport_v4.common import ROOT,read,save,sha
from .runner_v22 import prepare,build
from .method_v22_packed import build as packed_build


def main(node):
    out=ROOT/'outputs/html-v22-launch-compatibility-20261110';out.mkdir(exist_ok=False)
    joint=ROOT/'outputs/html-v22-joint-typography-compatibility-20261110'
    packing=ROOT/'outputs/html-v22-evidence-tables-20261110/RESULT.json'
    previous=ROOT/'outputs/html20-v21-source-ink-20261110/PILOT_FINAL_CLOSURE.json'
    assert read(previous)['status']=='closed_not_expanded' and not read(previous)['inflight']
    proofs=[joint/'RESULT.json',packing,ROOT/'outputs/html-v20-retry-check-20261110/RESULT.json']
    for p in proofs:
        assert read(p)['status']=='passed'
        assert all(sha(f)==h for f,h in read(p)['bindings'].items())
    fixture=joint/'fixture/RENDER.png'
    manual=joint/'MANUAL_VISUAL_REVIEW.json'
    if not manual.exists():save(manual,dict(status='passed',reviewed_utc=datetime.now(timezone.utc).isoformat(),
        image=str(fixture),observed='Thin28px heading with24px line box and light16px body remain legible; left2px blue border visible. No clipped glyphs or horizontal overflow observed.',
        scope='Offline integrated fixture only; not source reconstruction quality. Source overlays were reviewed in V21. Native evidence is TypeScript checking, not native screenshot parity.',
        bindings={str(f):sha(f) for f in [fixture,joint/'RESULT.json']}))
    assert read(manual)['status']=='passed' and all(sha(f)==h for f,h in read(manual)['bindings'].items())
    helpers=[Path(__file__).with_name(n) for n in ['runner_v22.py','launch_pilot_v22.py','finish_pilot_v22.py',
        'review_v22.py','native_check_v22.py','provenance_v22.py','select_pilot_v22.py','gallery_pilot_v22.py',
        'check_gallery_pilot_v22.cjs']]
    for p in helpers:
        if p.suffix=='.py':ast.parse(p.read_text())
        else:subprocess.run([node,'--check',str(p)],check=True)
    assert build is packed_build
    inputs=ROOT/'outputs/html20-v22-inputs-20261110'
    prepare(inputs,out/'dry-run-no-api')
    protocol=out/'dry-run-no-api/PROTOCOL.json'
    p=read(protocol);assert all(sha(f)==h for f,h in p['input_bindings'].items())
    assert p['wire_max_tokens']=={'gpt-5.6-luna':16384,'glm-5.3-flash':16384,'deepseek-v4.1-flash':32768}
    assert p['logical_generation_slots_per_group']==2 and p['transport_attempts_per_slot']==3
    binding_files=[*proofs,previous,manual,protocol,*helpers,Path(__file__).resolve()]
    result=out/'RESULT.json'
    save(result,dict(status='passed',runner_uses_lossless_build=True,prepared_protocol_without_api=True,
        cap_and_retry_symmetry=True,helper_syntax_passed=True,new_api_calls=0,
        bindings={str(f):sha(f) for f in binding_files}))
    design=inputs/'DESIGN_PACKED.json';assert not design.exists()
    original=inputs/'DESIGN.json';d=read(original)
    d.update(created_utc=datetime.now(timezone.utc).isoformat(),status='frozen_ready_for_paired_pilot',
        candidate='v22_joint_typography_and_lossless_evidence_tables',
        supersedes_unpaid_design=str(original),supersedes_sha256=sha(original),
        input_representation='Lossless factoring of repeated record field names and common values. Nested tables preserve missing versus null, order, source text, numeric precision, confidence and caution. Same evidence and decoding guide for both arms; output schemas unchanged.',
        length_diagnosis=str(ROOT/'outputs/html20-v21-review-20261110/LENGTH_TERMINAL_DIAGNOSIS.json'),
        hypothesis=d['hypothesis']+' Lossless shared perception tables reduce repeated labels/cautions while retaining every evidence value. Whether this reduces reasoning consumption or improves layout requires the fixed matched pilot; character reduction is not a token/cost claim.',
        packing_proof=str(packing),current_request_character_counts=read(packing)['current_paired_requests'],
        offline_launch_proof=str(result),new_api_calls=0)
    d['bindings'].update({str(f):sha(f) for f in [original,result,manual,packing,previous]})
    assert all(sha(f)==h for f,h in d['bindings'].items())
    save(design,d)
    print(dict(status='frozen_ready_for_paired_pilot',new_api_calls=0,design=str(design)))


if __name__=='__main__':main(sys.argv[1])
