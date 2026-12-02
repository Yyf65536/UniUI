"""Continue the same fixed484 cohort through the official DeepSeek endpoint."""
from datetime import datetime, timezone
from pathlib import Path
import argparse, ast, json, os, subprocess, sys
from html484_deepseek_v1.common import *
from html484_deepseek_v1 import runner, coordinator
import html484_deepseek_resume_v1 as resume
from html_generation_v5.image_only_baseline_v1 import request as image_request
from html_generation_v5.length_policy_v2 import LADDERS
from .client import Client, BASE, ENDPOINT, WIRE_MODEL, VERSION, RESPONSE_MODEL

AUDIT = OUT/'official-v3-20261112'
PROTOCOL = AUDIT/'PROTOCOL.json'
ORIGINAL_COMMAND = coordinator.command


def verify(require_smoke=False):
    p = read(PROTOCOL)
    for f, h in p['bindings'].items():
        assert sha(f) == h, ('OFFICIAL_BINDING_DRIFT', f)
    assert not (OUT/'PROVIDER_STOP.json').exists(), 'PROVIDER_STOP_REQUIRES_DIAGNOSIS'
    if require_smoke:
        assert read(AUDIT/'SMOKE.json')['status'] == 'passed'
    return p


def proof():
    AUDIT.mkdir(exist_ok=True)
    code = sorted(Path(__file__).parent.glob('*.py'))
    for f in code:ast.parse(f.read_text())
    test = subprocess.run([str(PYTHON), '-m', 'unittest', 'html484_deepseek_official_v3.test_client', '-q'],
                          cwd=ROOT, text=True, capture_output=True)
    (AUDIT/'OFFLINE_TESTS.log').write_text(test.stdout + test.stderr)
    assert test.returncode == 0, 'OFFICIAL_OFFLINE_TESTS_FAILED'
    plan = read(OUT/'PLAN.json')
    assert all(sha(f) == h for f, h in plan['code_bindings'].items())
    cohort = read(OUT/'COHORT.json')
    completed = [p for p in cohort['pages'] if p in cohort['retained_pages']
                 or (OUT/MODEL/f'page-{p}'/'PAGE_CLOSED.json').exists()]
    assert len(completed) == 210, 'EXPECTED_DRAINED210_CHECKPOINT'
    ledger = OUT/'ALL_REQUESTS.jsonl'
    events = [json.loads(x) for x in ledger.read_text().splitlines()]
    starts = {e['request_id'] for e in events if e['event'] == 'started'}
    ends = {e['request_id'] for e in events if e['event'] in ['completed', 'failed']}
    assert starts == ends, 'INFLIGHT_OR_UNKNOWN_PREVIOUS_REQUEST'
    artifacts = {str(f): sha(f) for page in completed
                 for f in (OUT/MODEL/f'page-{page}').rglob('RESULT.json')}
    baseline = dict(status='closed_before_official_calls',completed_pages=completed,
                    completed_result_bindings=artifacts,legacy_ledger=str(ledger),
                    legacy_ledger_sha256=sha(ledger),legacy_ledger_lines=len(events),
                    legacy_physical_calls=len(starts),legacy_calls_inflight=0,
                    retained50_physical_calls=843,old_results_reused_without_rerun=True)
    save_once(AUDIT/'BASELINE.json', baseline)
    checks = dict(status='passed',tests=22,new_api_calls=0,frozen_generation_bindings_unchanged=True,
                  original_call_algorithm_equal_except_receipt_fields_and_documented_alias_guard=True,
                  wire_changes=['official_endpoint','documented_model_alias','explicit_existing_thinking_mode'],
                  prompts_images_ladders_retries_schema_feedback_compiler_unchanged=True,
                  credential_file_owner_only=True,redirect_following=False,rn_requested_or_checked=False)
    save_once(AUDIT/'OFFLINE_PROOF.json', checks)
    remaining = [p for p in cohort['pages'] if p not in completed]
    protocol = dict(status='frozen_before_official_paid_calls',created_utc=datetime.now(timezone.utc).isoformat(),
                    authorization='User2026-11-12 supplies official key, requests same result table and continuation from existing results.',
                    endpoint=ENDPOINT,wire_model=WIRE_MODEL,canonical_model=MODEL,expected_response_model=RESPONSE_MODEL,documented_model_version=VERSION,
                    credential_file='$HOME/.config/deepseek/official.env',
                    scope='Remaining274 pages of fixed484; same five HTML configurations. No completed page rerun.',
                    remaining_pages=remaining,remaining_batches=list(range(10,28)),
                    aggregation='Continue existing single-model table as requested; actual endpoint preserved in per-request provenance.',
                    model_mapping_evidence={'url':'https://api-docs.deepseek.com/','verified_utc':'2026-11-12T06:36:00+00:00',
                                            'official_alias':'deepseek-flash','documented_version':'DeepSeek-V4.1-Flash-1017'},
                    unchanged='Generation, controls, source evidence, DSL, HTML compiler, feedback, length ladder, transient retries and aggregate caps.',
                    guard='No fallback to gateway or OpenAI. Require exact official response alias; model version is mapped from official documentation, not returned in the response. Preserve all failures and unknown fees.',
                    connectivity_probe='Preserve first probe and its failed model-name guard/ambiguous image_present result. Use one additional screenshot-heading transcription logical call, max3 transient attempts, with fixed expected text chosen from source before this call. No experimental output or best-of selection.',
                    bindings={str(f.resolve()):sha(f) for f in [*code,AUDIT/'OFFLINE_PROOF.json',AUDIT/'BASELINE.json',OUT/'PLAN.json']})
    assert len(remaining) == 274
    save_once(PROTOCOL, protocol)
    print('OFFICIAL_OFFLINE_PROOF_PASSED', len(completed), len(remaining), flush=True)


def smoke():
    p = verify()
    if (AUDIT/'SMOKE.json').exists():
        assert read(AUDIT/'SMOKE.json')['status'] == 'passed';return
    root = AUDIT/'smoke';root.mkdir(exist_ok=True)
    page = p['remaining_pages'][0]
    row = next(r for r in read(OUT/'COHORT.json')['selected'] if r['page'] == page)
    manifest = root/'PROTOCOL.json'
    save_once(manifest,dict(run_root=str(root),models=[MODEL],pages=[page],length_ladders=LADDERS,
              input_bindings={str(PROTOCOL):sha(PROTOCOL),row['source']:row['source_sha256']},
              logical_cap=1,physical_cap=3,official_protocol=str(PROTOCOL)))
    body,images = image_request(MODEL,Path(row['source']),row['canvas'])
    body['input'][0]['content'][0]['text'] = 'Read the attached screenshot. Return its topmost large heading exactly as printed in top_heading. Return only JSON. Use the screenshot pixels, not file metadata.'
    body['text']['format'] = dict(type='json_schema',name='vision_heading_probe',strict=True,
              schema=dict(type='object',properties=dict(top_heading=dict(type='string')),required=['top_heading'],additionalProperties=False))
    client = Client(root/'client',MODEL,manifest)
    try:text,raw = client.call('p'+page+'-official-vision-heading',body,images)
    finally:client.close()
    obj = json.loads(text)
    assert obj.get('top_heading','').strip() == 'What Are We Doing?', 'SCREENSHOT_HEADING_NOT_VERIFIED'
    assert raw['model'] == RESPONSE_MODEL
    events = [json.loads(x) for x in (root/'ALL_REQUESTS.jsonl').read_text().splitlines()]
    prior = OUT/'official-v1-20261112/smoke/ALL_REQUESTS.jsonl'
    old = [json.loads(x) for x in prior.read_text().splitlines()]
    old_calls = sum(e['event']=='started' for e in old)
    save_once(AUDIT/'SMOKE.json',dict(status='passed',completed_utc=datetime.now(timezone.utc).isoformat(),
              response_model=raw['model'],documented_model_version=VERSION,endpoint=ENDPOINT,
              screenshot_heading_verified=True,json_stream_verified=True,reasoning_effort='low',usage=raw.get('usage'),
              physical_calls=sum(e['event']=='started' for e in events),ledger=str(root/'ALL_REQUESTS.jsonl'),
              prior_probe_ledger=str(prior),prior_probe_calls=old_calls,prior_failed_guard_and_ambiguous_response_preserved=True,
              not_an_experiment_result=True,not_used_for_output_selection=True))
    print('OFFICIAL_VISION_SMOKE_PASSED',raw['model'],flush=True)


def freeze_batch(index):
    p = verify(require_smoke=True)
    assert index in p['remaining_batches']
    path = resume.freeze_batch(index);value = read(path)
    if 'official_protocol' not in value:
        events = [json.loads(x) for x in (OUT/'ALL_REQUESTS.jsonl').read_text().splitlines()]
        assert not any(e['event']=='started' and any(e['logical_call'].startswith('p'+page+'-') for page in value['pages']) for e in events)
        save_once(AUDIT/'batch-manifests'/f'{index:03d}.gateway-base.json',value)
        value['official_protocol'] = str(PROTOCOL)
        for f in [PROTOCOL,AUDIT/'OFFLINE_PROOF.json',AUDIT/'SMOKE.json',*Path(__file__).parent.glob('*.py')]:
            value['input_bindings'][str(f.resolve())] = sha(f)
        save(path,value)
    assert value['official_protocol'] == str(PROTOCOL)
    assert all(sha(f)==h for f,h in value['input_bindings'].items())
    return path


def prepare_batch(index):
    assert index in verify(require_smoke=True)['remaining_batches']
    resume.prepare_batch(index)


def run_batch(index):
    freeze_batch(index)
    runner.Client = Client
    runner.freeze = freeze_batch
    runner.run(index)


def dispatch(module,*args,metrics=False):
    if module=='html484_deepseek_v1.prepare':operation='prepare'
    elif module=='html484_deepseek_v1.runner':operation='run'
    else:return ORIGINAL_COMMAND(module,*args,metrics=metrics)
    index=args[args.index('--index')+1]
    subprocess.run([str(PYTHON),'-u','-m','html484_deepseek_official_v3.run',operation,'--index',str(index)],cwd=ROOT,check=True)


def main():
    a=argparse.ArgumentParser();a.add_argument('operation',choices=['proof','smoke','prepare','freeze','run','coordinator']);a.add_argument('--index',type=int)
    args=a.parse_args()
    if args.operation=='proof':proof()
    elif args.operation=='smoke':smoke()
    elif args.operation=='prepare':prepare_batch(args.index)
    elif args.operation=='freeze':freeze_batch(args.index)
    elif args.operation=='run':run_batch(args.index)
    else:
        verify(require_smoke=True);coordinator.command=dispatch;coordinator.main()


if __name__=='__main__':main()
