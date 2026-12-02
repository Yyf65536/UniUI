"""Resumable pilot stages with source-bound strict validation and no score input."""
import json,subprocess
from copy import deepcopy
from pathlib import Path
from viewport_v4.common import ROOT,NODE,read,save,sha
from viewport_v4.live import base
from viewport_v4.gates import gate
from viewport_v3.errors import parse_json,ContractError
from viewport_v3_live.client import TerminalBatch
from viewport_v8.correction_context_v1 import build
from paper_pipeline_v1_1.stage import validate_response
from paper_pipeline_v1_1.pipeline import compile_checked,postprocess
from paper_pipeline_v1_1.render import Emitter
from .prompts import dsl_request,source_images,feedback,code_body


class NamedClient:
    def __init__(self,client,arm):self.client,self.arm=client,arm
    def call(self,name,body,bindings):
        page,rest=name.split('-',1)
        return self.client.call(page+'-'+self.arm+'-'+rest,body,bindings)


def stage(client,dest,page,kind,index,entry,groups,pairs,model,evidence,shallow=None,background=None):
    dest=Path(dest);dest.mkdir(parents=True,exist_ok=True)
    if (dest/'ACCEPTED.json').exists():return read(dest/'ACCEPTED.json')
    correction=None
    for attempt in (1,2):
        body,bindings=dsl_request(model,kind,entry,groups,pairs,shallow,background,correction,source_advances=evidence)
        text,raw=client.call(f'p{page}-{kind}{index}-v{attempt}',body,bindings)
        (dest/f'v{attempt}.txt').write_text(text)
        value,report=validate_response(text,kind,entry,groups,shallow,background)
        save(dest/f'v{attempt}.DIAGNOSTICS.json',report)
        if report['pipeline_valid']:
            result=dict(canonical=report['canonical'],attempt=attempt,wire=value,group_ids=[g['id'] for g in groups])
            save(dest/'ACCEPTED.json',result);return result
        correction=build(text,value,report['issues']);save(dest/f'v{attempt}.CORRECTION.json',correction)
    raise TerminalBatch('STRUCTURAL_CORRECTION_EXHAUSTED:'+kind)


def emit_source(dest,shallow,local,entry):
    dest=Path(dest);dest.mkdir(parents=True,exist_ok=True)
    unified,code,proof=compile_checked(shallow,local,entry)
    for name,value in [('shallow',shallow),('local',local),('unified-dsl',unified),('COMPILE_PROOF',proof)]:save(dest/(name+'.json'),value)
    (dest/'GeneratedScreen.tsx').write_text(code)


def generate_dsl(client,model,page,entry,evidence,original,dest,crop):
    dest=Path(dest);dest.mkdir(parents=True,exist_ok=True)
    if (dest/'GENERATION_RESULT.json').exists():return read(dest/'GENERATION_RESULT.json')
    pairs=source_images(entry,original,dest/'source-crops',crop); groups=entry['preflight']['groups']
    shrows=[];history=[];bg=None
    for i,chunk in enumerate(base.batches(groups,12),1):
        a=stage(client,dest/f'shallow-{i:02d}',page,'shallow',i,entry,chunk,pairs[:1],model,evidence,background=bg)
        shrows+=a['canonical']['groups'];bg=a['canonical']['background'];history.append(a)
    sh=dict(schema='uniui-shallow-v2',background=bg,groups=shrows);local=[]
    for i,chunk in enumerate(base.batches(groups,3),1):
        sub=dict(sh,groups=[x for x in shrows if x['id'] in {g['id'] for g in chunk}])
        # G1 retains the frozen per-batch crop exposure. G0C1 provides all
        # anonymous detail crops, and does not claim zero grouping upstream cost.
        images=pairs if len(groups)==1 else pairs[:1]+[x for x in pairs[1:] if x[0].split()[0] in {g['id'] for g in chunk}]
        a=stage(client,dest/f'local-{i:02d}',page,'local',i,entry,chunk,images,model,evidence,shallow=sub)
        local+=a['canonical']['locals'];history.append(a)
    emit_source(dest,sh,dict(locals=local),entry)
    result=dict(status='compiled',structural_corrections=sum(x['attempt']-1 for x in history),all_stages_first=all(x['attempt']==1 for x in history))
    save(dest/'GENERATION_RESULT.json',result);return result


def measure(dest,entry,emitter,trusted=False):
    dest=Path(dest);result_path=dest/'evaluation/RESULT.json'
    if result_path.exists():return read(result_path)
    source=dest/'GeneratedScreen.tsx'; review=dest/'EXECUTION_REVIEW.json'
    if trusted:
        assert compile_checked(read(dest/'shallow.json'),read(dest/'local.json'),entry)[1]==source.read_text()
        audit=dict(passed=True,basis='Exact frozen strict DSL compiler output')
    else:
        audit=json.loads(subprocess.check_output([NODE,str(ROOT/'research/mobile_paper20_v1/code_review.cjs'),str(source)],text=True))
        save(dest/'CODE_REVIEW.json',audit)
    if not audit['passed']:
        return dict(status='execution_review_failed',errors=audit['issues'])
    save(review,dict(source_sha256=sha(source),execution_review_passed=True,basis=audit['basis']))
    result=emitter.measure(dest,entry,review)
    if trusted and result['status']!='render_failed':save(dest/'STRONG_GATE.json',gate(read(dest/'unified-dsl.json'),read(dest/'render/GeneratedScreen.json')))
    return result


def available(result):return result['status']=='measured_pending_visual_review'


def code_attempt(client,page,tag,body,bindings,dest,entry,emitter):
    dest=Path(dest);dest.mkdir(parents=True,exist_ok=True)
    if (dest/'ATTEMPT.json').exists():return read(dest/'ATTEMPT.json')
    text,raw=client.call(f'p{page}-{tag}',body,bindings);(dest/'response.txt').write_text(text)
    value,errors=parse_json(text,'direct_rn')
    good=not errors and isinstance(value,dict) and set(value)=={'tsx'} and isinstance(value['tsx'],str) and bool(value['tsx'].strip())
    if not good:r=dict(status='schema_failed',errors=errors or ['Exactly one nonempty tsx field required'])
    else:
        (dest/'GeneratedScreen.tsx').write_text(value['tsx']);r=measure(dest,entry,emitter)
        if r['status']=='render_failed':r=dict(r,errors=(dest/'evaluation/render.log').read_text()[-16000:])
    result=dict(r,text=text,folder=str(dest));save(dest/'ATTEMPT.json',result);return result


def generate_code(client,page,body,bindings,dest,entry,emitter):
    dest=Path(dest);dest.mkdir(parents=True,exist_ok=True);original=deepcopy(body)
    for attempt in (1,2):
        r=code_attempt(client,page,f'code-v{attempt}',body,bindings,dest/f'v{attempt}',entry,emitter)
        if available(r):return dict(r,structural_corrections=attempt-1,all_stages_first=attempt==1)
        body=deepcopy(original);body['input'][0]['content'].append(dict(type='input_text',text='ONE STRUCTURAL CORRECTION. Keep the unchanged task and content. Fix JSON/schema, TSX compile or execution-capability issues below; do not change layout constraints. PREVIOUS='+r['text']+'\nERRORS='+json.dumps(r.get('errors'),ensure_ascii=False)))
    return dict(r,structural_corrections=1,all_stages_first=False)


def visual_code(client,page,body,bindings,initial,dest,entry,emitter):
    if not available(initial):return dict(initial,feedback_eligible=False)
    b,images=feedback(body,bindings,initial['text'],Path(initial['folder'])/'render/GeneratedScreen.png','TSX JSON object')
    r=code_attempt(client,page,'visual-v1',b,images,dest,entry,emitter)
    return dict(r if available(r) else initial,feedback_eligible=True,feedback_accepted=available(r),feedback_attempt_folder=str(dest))


def visual_dsl(client,model,page,entry,evidence,original,source,dest,crop,emitter):
    source,dest=Path(source),Path(dest);dest.mkdir(parents=True,exist_ok=True)
    receipt=dest/'VISUAL_RESULT.json'
    if receipt.exists():return read(receipt)
    sh=read(source/'shallow.json');groups=entry['preflight']['groups']
    pairs=source_images(entry,original,dest/'source-crops',crop)
    body,images=dsl_request(model,'local',entry,groups,pairs,sh,source_advances=evidence)
    previous=[]
    for f in sorted(source.glob('local-*/ACCEPTED.json')):previous+=read(f)['wire']['groups']
    body,images=feedback(body,images,json.dumps(dict(groups=previous),ensure_ascii=False),source/'render/GeneratedScreen.png','local hierarchy JSON object; keep the supplied shallow plan')
    text,raw=client.call(f'p{page}-visual-v1',body,images);(dest/'response.txt').write_text(text)
    value,report=validate_response(text,'local',entry,groups,sh)
    save(dest/'DIAGNOSTICS.json',report);r=dict(status='schema_failed')
    if report['pipeline_valid']:
        try:
            emit_source(dest,sh,report['canonical'],entry);r=measure(dest,entry,emitter,True)
        except ContractError as exc:r=dict(status='compile_contract_failed',errors=exc.issues)
    good=available(r);result=dict(status='success',folder=str(dest if good else source),feedback_eligible=True,feedback_accepted=good,attempt_status=r['status'])
    save(receipt,result);return result


def offline_arms(source,dest,entry,emitter):
    dest=Path(dest)
    if (dest/'ARM_BINDINGS.json').exists():return {k:Path(v['folder']) for k,v in read(dest/'ARM_BINDINGS.json').items()}
    return postprocess(source,dest,entry,emit=emitter)
