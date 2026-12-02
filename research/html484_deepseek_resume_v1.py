"""Continue the frozen HTML484 run after one source-contract failure.

This adapter changes failure propagation only: an OCR ownership preservation
failure becomes a failed structured-route page, while untouched raw controls
and unrelated pages continue. No frozen method, prompt, cap or result is edited.
"""
from copy import deepcopy
from datetime import datetime,timezone
from pathlib import Path
import argparse,json,subprocess
from html484_deepseek_v1.common import *
from html484_deepseek_v1 import prepare as preparation,offline,runner,coordinator
from html50_deepseek_v1.coverage import improve

AUDIT=OUT/'resume-v1-20261112'
PROTOCOL=AUDIT/'PROTOCOL.json'
ORIGINAL_SOURCE_ONE=preparation.old_prepare.source_one
ORIGINAL_COMMAND=coordinator.command


def source_one(row,binary):
    value=ORIGINAL_SOURCE_ONE(row,binary)
    if value['status']!='prepared':return value
    try:improve(value['entry'])
    except AssertionError as error:
        if str(error)!='EXISTING_OCR_OWNERSHIP_CHANGED':raise
        f=AUDIT/'source-failures'/f"{row['page']}.json"
        save_once(f,dict(status='source_contract_failed',page=row['page'],stage='coverage_ownership_preservation',reason=str(error),
            original_input=str(preparation.old_prepare.OUT/'inputs'/row['page']/'PREPARED.json'),
            original_input_sha256=sha(preparation.old_prepare.OUT/'inputs'/row['page']/'PREPARED.json'),
            raw_inputs_unchanged=True,method_guard_not_relaxed=True,retained_in_denominator=True,new_api_calls=0))
        result=deepcopy(value);result.update(status='source_contract_failed',reason='coverage:'+str(error),failure_receipt=str(f))
        return result
    return value


def verify():
    p=read(PROTOCOL)
    for f,h in p['bindings'].items():assert sha(f)==h,('RESUME_BINDING_DRIFT',f)
    assert not (OUT/'PROVIDER_STOP.json').exists(),'PROVIDER_STOP_REQUIRES_DIAGNOSIS'
    return p


def prepare_batch(index):
    verify();preparation.old_prepare.source_one=source_one;preparation.batch(index)


def freeze_batch(index):
    verify();manifest=offline.freeze(index);p=read(manifest)
    if 'resume_protocol' not in p:
        pages=set(p['pages'])
        f=OUT/'ALL_REQUESTS.jsonl'
        events=[json.loads(s) for s in f.read_text().splitlines()] if f.exists() else []
        assert not any(e['event']=='started' and any(e['logical_call'].startswith('p'+page+'-') for page in pages) for e in events),'BATCH_ALREADY_HAS_PAID_CALLS'
        # Preserve the original generated manifest before adding the adapter's
        # provenance. Both versions precede the first paid call for this batch.
        save_once(AUDIT/'batch-manifests'/f'{index:03d}.base.json',p)
        p['resume_protocol']=str(PROTOCOL)
        for f in [PROTOCOL,Path(__file__).resolve(),AUDIT/'OFFLINE_PROOF.json']:
            p['input_bindings'][str(f)]=sha(f)
        for page in pages:
            f=AUDIT/'source-failures'/f'{page}.json'
            if f.exists():p['input_bindings'][str(f)]=sha(f)
        save(manifest,p)
    assert p['resume_protocol']==str(PROTOCOL)
    return manifest


def run_batch(index):
    freeze_batch(index);runner.run(index)


def proof():
    AUDIT.mkdir(exist_ok=True)
    plan=read(OUT/'PLAN.json');assert all(sha(f)==h for f,h in plan['code_bindings'].items())
    checks=[]
    for batch in range(5):
        dest=OUT/'batches'/f'{batch:03d}'
        assert (dest/'BATCH_CLOSED.json').exists()
        protocol=read(dest/'EXECUTION_PROTOCOL.json')
        assert all(sha(f)==h for f,h in protocol['input_bindings'].items())
        for f in sorted((dest/'inputs').glob('*/PREPARED.json')):
            v=read(f)
            if v['status']!='prepared':continue
            entry,audit=improve(v['entry']);folder=dest/'coverage'/v['page']
            assert entry==read(folder/'ENTRY.json') and audit==read(folder/'COVERAGE.json')
            checks.append(v['page'])
    assert len(checks)==80
    cohort=read(OUT/'COHORT.json');rows={r['page']:r for r in cohort['selected']}
    preparation.old_prepare.OUT=OUT/'batches/005'
    failed=source_one(rows['3714'],OLD/'source-ocr')
    assert failed['status']=='source_contract_failed'
    original=read(OUT/'batches/005/inputs/3714/PREPARED.json')
    assert failed['raw_input']==original['raw_input'] and failed['bindings']==original['bindings']
    valid=source_one(rows['3497'],OLD/'source-ocr')
    assert valid==read(OUT/'batches/005/inputs/3497/PREPARED.json')
    passed=dict(status='passed',already_completed_coverage_identical=checks,valid_input_pass_through_identical='3497',
        known_failed_input_classified='3714',raw_ocr_uied_unchanged=True,existing_plan_and_batch_bindings_unchanged=True,
        no_existing_result_overwritten=True,new_api_calls=0,html_only=True)
    save_once(AUDIT/'OFFLINE_PROOF.json',passed)
    p=dict(status='frozen_before_resume_calls',scope='Remaining354 of original484; DeepSeek HTML only; same5 main configurations, same budgets and methods.',
        change='Convert exactly the source ownership preservation assertion into the already-planned per-page source_contract_failed status. Raw controls remain unchanged. No parser/compiler/DSL/generation correction.',
        source_failure_policy='Failed structured route retains page in denominator; no source fallback, relaxed validation, sample replacement or regenerated historical success.',
        existing_transport_failures='All exhausted3-attempt calls and unknown fees remain. No extra retries or recovery requests for closed failures.',
        bindings={str(f):sha(f) for f in [Path(__file__).resolve(),OUT/'PLAN.json',AUDIT/'OFFLINE_PROOF.json']})
    save_once(PROTOCOL,p);print('RESUME_OFFLINE_PROOF_PASSED',len(checks),flush=True)


def dispatch(module,*args,metrics=False):
    if module=='html484_deepseek_v1.prepare':
        assert args[0]=='batch';operation='prepare'
    elif module=='html484_deepseek_v1.runner':operation='run'
    else:return ORIGINAL_COMMAND(module,*args,metrics=metrics)
    index=args[args.index('--index')+1]
    subprocess.run([str(PYTHON),'-u','-m','html484_deepseek_resume_v1',operation,'--index',str(index)],cwd=ROOT,check=True)


def main():
    a=argparse.ArgumentParser();a.add_argument('operation',choices=['proof','prepare','freeze','run','coordinator']);a.add_argument('--index',type=int);args=a.parse_args()
    if args.operation=='proof':proof();return
    verify()
    if args.operation=='prepare':prepare_batch(args.index)
    elif args.operation=='freeze':freeze_batch(args.index)
    elif args.operation=='run':run_batch(args.index)
    else:coordinator.command=dispatch;coordinator.main()


if __name__=='__main__':main()
