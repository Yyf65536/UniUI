"""Fresh fixed20 requested-model within-model study59, separate from all closed runs."""
import fcntl
import json
import math
import os
import random
import traceback
from copy import deepcopy
from pathlib import Path
from PIL import Image
from viewport_v4.common import ROOT, read, save, sha, now
from .official_model_client59 import Client as Official, StopRun, TerminalBatch, load_key, BASE
from viewport_v3.errors import parse_json
from viewport_v3.contracts import check_shallow
from viewport_v4.contracts import check_local
from viewport_v4.live import base
from viewport_v4.compiler import compose
from viewport_v6.compiler import compile_rn
from .probe import system_proxy
from .probe_stage_v7 import stage
from .model_transport59 import transport_body, MODELS
from .direct_rn_v2 import request as direct_request
from .producer_v14 import GUIDE, PREFIX
from .source_advance_evidence_v3 import validated_chunk, compact

OUT = ROOT/'outputs/viewport-v8-repair-ablation-20261105'
OLD = OUT/'fixed20-within-model-study-18-inputbinding1'
CACHE = OUT/'offline-source-brackets50-local-recovery1'
MODEL = os.environ['UNIUI_STUDY59_MODEL']
assert MODEL in MODELS
SUITE=OUT/'model-extension59-20261107'
N=SUITE/MODEL
ARMS = ['full', 'direct_rn', 'minus_orientation', 'minus_feedback', 'raw']
CAPS = {'full':110, 'direct_rn':25}


class Client(Official):
    def __init__(self, arm):
        import httpx2
        from openai import OpenAI
        self.root=N/arm; self.cap=CAPS[arm]; self.key=load_key(); self.expected_model=MODEL
        proxy=system_proxy(); assert proxy==read(N/'PROTOCOL.json')['system_proxy']
        self.api=OpenAI(api_key=self.key,base_url=BASE,max_retries=0,
            http_client=httpx2.Client(proxy=proxy,trust_env=False,follow_redirects=False,
                verify=True,timeout=httpx2.Timeout(300,connect=30)))

    def call(self, name, body, images):
        try:
            return super().call(name, transport_body(body), images)
        except TerminalBatch as exc:
            events=[e for e in self.events() if e['stage']==name and e['event']=='completed']
            raw=read(events[-1]['response_file']) if events else {}
            reason=(raw.get('incomplete_details') or {}).get('reason')
            if raw.get('status')=='incomplete' and reason=='max_output_tokens':
                save(self.root/('LENGTH_TERMINAL-'+name+'.json'),dict(stage=name,
                    response_file=events[-1]['response_file'],usage=raw.get('usage'),no_retry=True))
                raise TerminalBatch('LENGTH_TERMINAL_NO_RETRY') from None
            save(self.root/'STOP.json',dict(stage=name,error=str(exc),reason='unexpected_response_terminal'))
            raise StopRun('UNEXPECTED_RESPONSE_TERMINAL') from None


def verify():
    assert sha(N/'PROTOCOL.json')==read(N/'PROTOCOL_BINDING.json')['sha256']
    assert sha(N/'FREEZE.json')==read(N/'PROTOCOL.json')['freeze_sha256']
    for manifest in [N/'FREEZE.json',OLD/'FREEZE.json',CACHE/'FREEZE.json',
            ROOT/'outputs/uniform-viewport20-3model-20261103/UPSTREAM_FREEZE.json',
            OUT/'paper-feedback-v6-within-model54/CLOSURE_HASHES.json',OUT/'paper-delivery55/CLOSURE_HASHES.json',
            OUT/'terra-fixed20-within-model58-http503-recovery1/CLOSURE_HASHES.json']:
        values=read(manifest); values=values.get('bindings',values)
        assert all(sha(p)==h for p,h in values.items()),str(manifest)


def prepare():
    assert not N.exists()
    assert read(SUITE/'MODEL_AVAILABILITY.json')['requested'][MODEL]
    for path in [OLD/'process.lock',OUT/'openai-source-brackets-probe51/process.lock',
                 OUT/'glm-deepseek-unified-probe56-local-recovery1/process.lock']:
        with path.open('a') as lock: fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    assert all(sha(p)==h for p,h in read(OLD/'FREEZE.json').items())
    assert not (OUT/'offline-divider-axis-19/isolated-expo/.uniui-render.lock').exists()
    sources=read(OLD/'SOURCES.json'); pages=read(OLD/'PROTOCOL.json')['pages']
    assert len(pages)==20 and set(pages)==set(sources)
    N.mkdir(); save(N/'SOURCES.json',sources); save(N/'SOURCE_GOLD.json',read(OLD/'SOURCE_GOLD.json'))
    rng=random.Random(20261106); first=['full']*10+['direct_rn']*10; rng.shuffle(first)
    schedule=[dict(page=p,arm=a) for p,f in zip(pages,first) for a in (f,'full' if f=='direct_rn' else 'direct_rn')]
    save(N/'SCHEDULE.json',schedule)
    matrix=[dict(model=MODEL,page=p,arm=a,status='not_run',metrics=None,render_folder=None,
                 first_generation_evaluable=None) for p in pages for a in ARMS]
    save(N/'INITIAL_MATRIX.json',matrix); save(N/'MATRIX.json',matrix)
    dry=[]
    for arm in CAPS: (N/arm).mkdir()
    for p in pages:
        entry=sources[p];groups=entry['preflight']['groups']; cached=read(CACHE/(p+'.json'))
        evidence=validated_chunk(entry,groups,cached)
        folder=N/'full'/('page-'+p); (folder/'crops').mkdir(parents=True)
        with Image.open(entry['receipt']['reference']) as im:
            for g in groups:
                b=g['box'];im.crop([math.floor(b[0]),math.floor(b[1]),math.ceil(b[2]),math.ceil(b[3])]).save(folder/'crops'/(g['id']+'.png'))
        direct=N/'direct_rn'/('page-'+p); direct.mkdir()
        body,bindings=direct_request(MODEL,entry,direct/'crops')
        data=json.loads(body['input'][0]['content'][0]['text'].split('SHARED_SOURCE_EVIDENCE=',1)[1])
        table=compact(evidence,{'groups':data['group_local_source_evidence']})
        table['source_lookup']='same group SHARED_SOURCE_EVIDENCE.group_local_source_evidence.source_ocr'
        body['input'][0]['content'].append(dict(type='input_text',text=GUIDE+PREFIX+json.dumps(table,ensure_ascii=False,separators=(',',':'))))
        transported=transport_body(body)
        assert transported['model']==MODEL and transported['reasoning']=={'effort':'low'}
        assert all(sha(im['path'])==im['sha256'] for im in bindings)
        assert table['groups'].keys()==evidence.keys()
        save(direct/'REQUEST_TEMPLATE.json',body);save(direct/'IMAGE_BINDINGS.json',bindings)
        dry.append(dict(page=p,source_bracket_rows=sum(map(len,evidence.values())),direct_images=len(bindings),
                        same_source_width_evidence=True,request_sent=False))
    save(N/'DRY_REQUEST_CHECKS.json',dry)
    files=list((ROOT/'research').glob('viewport_v*/*.py'))+list((ROOT/'research/viewport_v8').glob('*.cjs'))
    files+=list((ROOT/'renderers').glob('*diagnostics*.js'))
    files += [ROOT/'scripts/local_pilot.py',ROOT/'src/uniui/fullpage_metrics.py',ROOT/'src/uniui/element_metrics.py',
              ROOT/'research/run_blind_eval_twenty.py',ROOT/'.local/evaluation-vision-ocr-v1',
              ROOT/'outputs/expanded178-crossmodel-20261028/FINAL_METRIC_PROTOCOL.json']
    files+=list(N.rglob('*.json'))+list(N.rglob('*.png'))+[SUITE/'MODEL_AVAILABILITY.json',SUITE/'SUITE_PROTOCOL.json']
    files.remove(N/'MATRIX.json')
    for p,e in sources.items():
        for k in ['source','native_content','reference']:
            assert sha(e['receipt'][k])==e['receipt'][k+'_sha256'];files.append(Path(e['receipt'][k]))
        ocr=e['review']['ocr_path']; expected=e['review'].get('ocr_sha256',read(OLD/'FREEZE.json').get(ocr)); assert expected and sha(ocr)==expected; files.append(Path(ocr))
        files.append(CACHE/(p+'.json'))
    weights=read(ROOT/'outputs/uniform-viewport20-3model-20261103/PROTOCOL.json')['metric_weight_bindings']
    assert all(sha(p)==h for p,h in weights.items()); files += [Path(p) for p in weights]
    save(N/'FREEZE.json',{str(p):sha(p) for p in files})
    initial=sum(math.ceil(len(e['preflight']['groups'])/12)+math.ceil(len(e['preflight']['groups'])/3) for e in sources.values())
    assert initial==89
    save(N/'PROTOCOL.json',dict(created=now(),model=MODEL,reasoning='low',pages=pages,arms=ARMS,
        endpoint=BASE+'/responses',credential_source='local owner-readable official.env; secret never copied',system_proxy=system_proxy(),
        initial_full_stages=89,initial_direct_requests=20,physical_caps=CAPS,combined_physical_cap=135,
        max_output_tokens=16384,sdk_retries=0,structural_corrections_per_stage=1,
        direct_correction='JSON wrapper only; no TSX/code/visual repair',connection_attempts_max=3,backoff_seconds=[5,15],
        length_retry=False,score_reroll=False,provider_stop='Permission/balance/policy and other provider errors stop entire run',
        budget_stop='Attempted page fails; remaining tasks in capped arm not_run. Never enlarge cap automatically.',
        full_producer='producer_v14 / probe_stage_v7 / owned_root_diagnostics_v2; same as Terra51 and unified56',
        direct_producer='direct_rn_v2 plus identical source-only width brackets; no generated DSL provided',
        offline_method='original orientation chain then fixed feedback_v6; no score-driven selection or new API',
        arms_definition={'full':'orientation+feedback_v6','minus_orientation':'feedback_v6 only','minus_feedback':'orientation only','raw':'neither','direct_rn':'direct TSX'},
        ablation_scope='Same generated DSL; removal of post-generation deterministic modules, not generation-time ablation',
        first_definition='All initial logical model responses accepted and final artifact renderable; no structural corrections. Transport retries separate.',
        evaluation='Same isolated RN renderer/typecheck, geometry and source anchors as54; 14 metrics on all available renders regardless of boundary conformance',
        local_error='Preserve and stop for versioned local recovery; never regenerate a completed paid stage',
        comparison='within each selected model only; not ranking or isolated DSL causal attribution; budgets/decomposition differ',
        limitations=['fixed20 development sources not held-out','single generation per page/arm','Same producer14 as completed Terra58; old GLM/DS producer9 results stay separate'],
        docs=['https://developers.openai.com/api/docs/models/'+MODEL],freeze_sha256=sha(N/'FREEZE.json')))
    save(N/'PROTOCOL_BINDING.json',{'sha256':sha(N/'PROTOCOL.json')})
    save(N/'PROGRESS.json',dict(status='prepared',pid=None,completed_tasks=0,results=[]))
    verify();print('prepared100cells/109initial requests/135physical cap',flush=True)


def full(client,page,entry):
    folder=N/'full'/('page-'+page);groups=entry['preflight']['groups']
    overview=[('canonical application viewport',Path(entry['receipt']['reference']))]
    shrows=[];background=None;stages=[];cache=read(CACHE/(page+'.json'))
    for i,chunk in enumerate(base.batches(groups,12),1):
        value,meta=stage(client,folder,page,'shallow',i,entry,chunk,overview,background=background,model=MODEL,source_advances=cache)
        shrows+=value['groups'];background=value['background'];stages.append(meta)
    shallow=base.check(check_shallow(dict(schema='uniui-shallow-v2',background=background,groups=shrows),groups))
    save(folder/'shallow.json',shallow);locals_=[]
    for i,chunk in enumerate(base.batches(groups,3),1):
        ids={g['id'] for g in chunk};sub=dict(shallow,groups=[g for g in shallow['groups'] if g['id'] in ids])
        images=overview+[(g['id']+' canonical crop',folder/'crops'/(g['id']+'.png')) for g in chunk]
        value,meta=stage(client,folder,page,'local',i,entry,chunk,images,sub,model=MODEL,source_advances=cache)
        locals_+=value['locals'];stages.append(meta)
    local=base.check(check_local({'locals':locals_},shallow,groups));save(folder/'local.json',local)
    unified=compose(shallow,local,entry['preflight']);code,proof=compile_rn(unified)
    save(folder/'unified-dsl.json',unified);save(folder/'COMPILE_PROOF.json',proof)
    (folder/'GeneratedScreen.tsx').write_text(code)
    return dict(status='generated_pending_render',folder=str(folder),all_stages_first=all(s['attempt']==1 for s in stages),
                structural_corrections=sum(s['attempt']==2 for s in stages),stages=len(stages))


def direct(client,page):
    folder=N/'direct_rn'/('page-'+page);body=read(folder/'REQUEST_TEMPLATE.json');bindings=read(folder/'IMAGE_BINDINGS.json')
    for attempt in (1,2):
        text,_=client.call(f'p{page}-direct-v{attempt}',body,bindings);(folder/f'v{attempt}.txt').write_text(text)
        value,errors=parse_json(text,'direct_rn')
        valid=not errors and isinstance(value,dict) and set(value)=={'tsx'} and isinstance(value['tsx'],str) and bool(value['tsx'].strip())
        save(folder/f'v{attempt}.VALIDATION.json',dict(valid=valid,parse_errors=errors))
        if valid:
            (folder/'GeneratedScreen.tsx').write_text(value['tsx'])
            return dict(status='generated_pending_review',folder=str(folder),all_stages_first=attempt==1,structural_corrections=attempt-1)
        body['input'][0]['content'].append(dict(type='input_text',text='Correct the JSON transport only. Return one nonempty tsx string field. Previous response: '+text))
    raise TerminalBatch('DIRECT_JSON_CORRECTION_EXHAUSTED')


def run():
    with (N/'process.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);verify()
        progress=read(N/'PROGRESS.json');assert progress['status']=='prepared'
        progress.update(status='generating',pid=os.getpid());save(N/'PROGRESS.json',progress)
        clients={};capped=set();sources=read(N/'SOURCES.json')
        try:
            for task in read(N/'SCHEDULE.json'):
                arm,page=task['arm'],task['page'];progress['current_task']=task;save(N/'PROGRESS.json',progress)
                if arm in capped: result=dict(status='not_run',error='ARM_PHYSICAL_CAP',folder=None)
                else:
                    if arm not in clients:clients[arm]=Client(arm)
                    try:result=full(clients[arm],page,sources[page]) if arm=='full' else direct(clients[arm],page)
                    except (TerminalBatch,StopRun) as exc:
                        if isinstance(exc,StopRun) and str(exc)!='PHYSICAL_CAP':raise
                        if str(exc)=='PHYSICAL_CAP':capped.add(arm)
                        result=dict(status='generation_failed',error=str(exc),folder=None,all_stages_first=False)
                save(N/arm/('page-'+page)/'GENERATION_RESULT.json',result)
                progress['results'].append(dict(task,**result));progress['completed_tasks']+=1
                save(N/'PROGRESS.json',progress);print(page,arm,result['status'],flush=True)
            verify();progress['status']='generation_complete_pending_review_render_metrics'
        except Exception as exc:
            progress.update(status='stopped',error=type(exc).__name__+':'+str(exc))
            save(N/'STOP.json',dict(created=now(),error=progress['error'],current_task=progress['current_task'],traceback=traceback.format_exc()))
            raise
        finally:
            for client in clients.values():client.close()
            progress['pid']=None;save(N/'PROGRESS.json',progress)


if __name__=='__main__':
    import sys
    {'prepare':prepare,'run':run}[sys.argv[1]]()
