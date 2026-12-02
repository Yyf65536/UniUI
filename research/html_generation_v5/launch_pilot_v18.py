"""Serialize the bounded content-frame pilot after existing requests finish."""
from datetime import datetime, timezone
from pathlib import Path
import fcntl
import json
import subprocess
import sys
import time
from viewport_v4.common import ROOT, read, save, sha
from .runner_v18 import prepare
from .reuse_direct_v18 import reuse


def main(node):
    source=ROOT/'outputs/html20-v17-fonts-20261110'
    compat=ROOT/'outputs/html-v18-content-frame-compatibility-20261110/RESULT.json'
    target=ROOT/'outputs/html20-v18-content-frame-20261110'
    with (ROOT/'outputs/html20-v18-pilot-launch.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        deadline=time.monotonic()+5400
        print('Waiting for offline compatibility and terminal V17 model requests; no API calls yet.',flush=True)
        while not compat.exists() or not (source/'SUMMARY.json').exists():
            if time.monotonic()>deadline:raise TimeoutError('Prerequisites did not complete')
            time.sleep(10)
        assert read(compat)['status']=='passed'
        assert all(sha(f)==h for f,h in read(compat)['bindings'].items())
        for f in source.glob('*/groups/*/*/*/requests.jsonl'):
            events=[json.loads(x) for x in f.read_text().splitlines()]
            closed={x['request_id'] for x in events if x['event'] in ('completed','failed')}
            assert all(x['request_id'] in closed for x in events if x['event']=='started')
        prepare(ROOT/'outputs/html20-v17-font-inputs-20261110',target)
        selector=Path(__file__).with_name('select_pilot_v18.py')
        full_selector=Path(__file__).with_name('select_candidate_v18.py')
        pages=['1492','1963','2818']
        save(target/'DEVELOPMENT_PLAN.json',dict(created_utc=datetime.now(timezone.utc).isoformat(),
            all20_development=True,pilot_pages=pages,conditional_extension_pages=read(target/'PROTOCOL.json')['pages'],
            hypothesis='Explicit content-root layout/style reduces confusion between fixed ownership bounds and visible content, while preserving operational typed Mobile hierarchy. All font evidence and geometry diagnostics remain identical between arms.',
            compatibility=str(compat),compatibility_sha256=sha(compat),
            budget='Two physical attempts per group per arm. Luna16K; GLM32K on both arms after recorded16K truncation; DeepSeek32K. New DSL for all three models. Complete unchanged V17 Direct reused for Luna/DeepSeek with byte-identical initial requests and all failed corrections/guards. GLM Direct freshly generated under its new symmetric wire cap. No repeated independent Direct samples or winner mixing.',
            wire_preflight='First generate the previously truncated GLM1963g04 under the new contract and32K cap. This is the actual first-stage cell, reused by the main run. If the transport rejects the32K parameter, stop the pilot and retain this partial attempt; do not launch the other groups.',
            pilot_gate='All45 renders. All models own and relative full-vs-Direct SSIM nondecreased vs V14 same3; Luna relative gain>=0.003. Own LPIPS increase<=0.003 and character-F1 loss<=0.003. Failure means no same20 expansion. This joint representation/budget development test is not an isolated causal ablation.',
            selector=str(selector),selector_sha256=sha(selector),
            full20_gate='If pilot passes, all300 renders; each model own and relative SSIM nondecreased vs frozenV11; Luna relative gain>=0.003; character-F1 loss<=0.003, LPIPS increase<=0.003. Same fixed20; no held-out claim or model/page mixing.',
            full20_selector=str(full_selector),full20_selector_sha256=sha(full_selector),
            prior_failures_preserved=True,launcher=str(Path(__file__).resolve()),launcher_sha256=sha(__file__)))
        save(target/'PILOT_START.json',dict(started_utc=datetime.now(timezone.utc).isoformat(),pages=pages,
             preceding_run=str(source),preceding_summary_sha256=sha(source/'SUMMARY.json'),new_paid_calls_before_start=0))
        args=[sys.executable,'-m','html_generation_v5.runner_v18',str(target),node]
        subprocess.run([*args,'--pages','1963','--models','glm-5.3-flash','--initial-dsl-only','--first-group','g04'],check=True,cwd=ROOT)
        folder=target/'glm-5.3-flash/groups/1963/dsl/g04'
        events=[json.loads(x) for x in (folder/'requests.jsonl').read_text().splitlines()]
        completed=[e for e in events if e['event']=='completed']
        length=[e for e in events if e['event']=='failed' and (e.get('transport') or {}).get('finish_reason')=='length']
        accepted_wire=bool(completed or length)
        save(target/'WIRE_PREFLIGHT.json',dict(parameter_accepted=accepted_wire,first_status=read(folder/'FIRST.json')['status'],
             model='glm-5.3-flash',page='1963',group='g04',wire_max_tokens=32768,
             counted_as_actual_generation=True,physical_attempts=sum(e['event']=='started' for e in events),
             bindings={str(f):sha(f) for f in [folder/'FIRST.json',folder/'requests.jsonl']}))
        if not accepted_wire:
            save(target/'PREFLIGHT_CLOSURE.json',dict(status='stopped_wire_preflight',full_pilot_started=False,
                 reason='No completed or length-terminal response established acceptance of32K; preserve failed attempts and stop additional calls.',
                 bindings={str(target/'WIRE_PREFLIGHT.json'):sha(target/'WIRE_PREFLIGHT.json')}))
            print('32K wire preflight failed; no further paid calls.',flush=True)
            return
        reuse(source,target,pages,['gpt-5.6-luna','deepseek-v4.1-flash'])
        subprocess.run([*args,'--pages',*pages],check=True,cwd=ROOT)


if __name__=='__main__':
    main(sys.argv[1])
