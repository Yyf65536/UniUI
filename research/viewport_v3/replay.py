"""Offline-only 20-source / saved-response regression. Does not generate scores."""
import argparse
import collections
import hashlib
import json
import socket
from pathlib import Path

from PIL import Image
from viewport20.run import check_bindings, MODELS
from .grouping import preflight
from .pipeline import validate_text, compile_validated, evidence_binding
from .errors import ContractError
from .gpt_draft import build_draft, response_text


def read(path):return json.loads(path.read_text())
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def deny(*args,**kwargs):raise RuntimeError('OFFLINE_REPLAY_NETWORK_FORBIDDEN')


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--source',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();source=args.source.resolve();dest=args.output.resolve()
    if dest==source or source in dest.parents:
        raise ValueError('OUTPUT_MUST_BE_OUTSIDE_FROZEN_EXPERIMENT')
    socket.socket.connect=deny;socket.create_connection=deny
    check_bindings()
    before={str(p):sha(p) for p in source.rglob('*') if p.is_file()}
    protocol=read(source/'PROTOCOL.json')
    bound={}
    for key in ('implementation_bindings','metric_weight_bindings','protected_historical_bindings'):
        bound.update(protocol[key])
    for recovery in ('input-range-recovery-3','length-continuation-4'):
        receipt=read(source/recovery/'RECOVERY.json')
        for key in ('bindings','original_failure_artifacts','preserved_artifacts'):
            bound.update(receipt.get(key,{}))
    for p,h in bound.items():assert sha(Path(p))==h,p
    dest.mkdir(parents=True,exist_ok=False)
    (dest/'PRESERVED_BEFORE.json').write_text(json.dumps(before,indent=2)+'\n')
    mapping=read(source/'INPUT_MAPPING.json');cohort=read(source/'COHORT.json')['pages']
    assert len(mapping)==20 and set(cohort)=={v['page'] for v in mapping.values()}
    preflights=[];stages=[];cells=[];compiles=[];images=[];drafts=[]
    for ident,item in mapping.items():
        page=item['page'];receipt=item['receipt']
        for key,hkey,size in [('source','source_sha256',receipt['native_size']),
                              ('native_content','native_content_sha256',receipt['native_content_size']),
                              ('reference','reference_sha256',receipt['canvas'])]:
            p=Path(receipt[key]);assert sha(p)==receipt[hkey]
            with Image.open(p) as im:assert list(im.size)==size;im.verify()
            images.append({'page':page,'kind':key,'sha256':receipt[hkey],'size':size})
        base=source/'length-continuation-4/guigroup/gpt-6.1-sol'/('page-'+ident)
        def group_file(rel):
            return json.loads((base/rel).read_text().replace('```json','').replace('```','').strip())
        pre=preflight(group_file('group/'+ident+'.json'),group_file('group/'+ident+'_function.json'),
                      group_file('final/'+ident+'.json'),receipt['native_content_size'],receipt['canvas'])
        preflights.append({'page':page,**pre})
        if pre['request_ready']:
            draft=build_draft(pre,'gpt-5.6-terra',[receipt['reference'],receipt['native_content']])
            # Persist the manifest and schema text, not multi-megabyte base64 image copies.
            body=draft.pop('body');content=body['input'][0]['content']
            drafts.append({'page':page,**draft,'model':body['model'],
                'reasoning':body['reasoning'],'max_output_tokens':body['max_output_tokens'],
                'body_sha256':hashlib.sha256(json.dumps(body,sort_keys=True).encode()).hexdigest(),
                'schema_prompt':content[0]['text']})
        for model in MODELS:
            folder=source/model/('page-'+page);gen=read(folder/'GENERATION.json')
            cell={'model':model,'page':page,'original_status':gen['status'],'original_error':gen.get('error'),
                  'new_preflight_valid':pre['valid'],'new_request_ready':pre['request_ready']}
            if not (folder/'groups.json').exists():
                cell['saved_output_replay']='no_downstream_output'
                cells.append(cell);continue
            frozen_groups=read(folder/'groups.json')
            # Output generated against old crops cannot validate changed evidence.
            matches=pre['valid'] and len(pre['groups'])==len(frozen_groups) and all(
                any(g['id']==old['id'] and g['native_box']==old['native_box'] and
                    g.get('native_core_box')==old.get('native_core_box') for g in pre['groups'])
                for old in frozen_groups)
            cell['adapted_evidence_matches_original']=matches
            cell['adapted_local_generation_status']='not_run' if not matches else 'saved_evidence_compatible'
            for file in sorted(folder.glob('shallow-*.txt')):
                result=validate_text('shallow',file.read_text(),frozen_groups)
                stages.append({'model':model,'page':page,'stage':'shallow','file':str(file),
                    'binding':'original_frozen_groups','valid':result['valid'],
                    'issues':result['issues'],'normalization':result.get('normalization',[])})
            shallow=read(folder/'shallow-accepted.json') if (folder/'shallow-accepted.json').exists() else None
            for file in sorted(folder.glob('local-*.txt')):
                assert shallow is not None
                result=validate_text('local',file.read_text(),frozen_groups,shallow)
                stages.append({'model':model,'page':page,'stage':'local','file':str(file),
                    'binding':'original_frozen_groups','valid':result['valid'],
                    'issues':result['issues'],'normalization':[]})
            if gen['status']=='compiled_to_source':
                code,proof,normalization=compile_validated(shallow,read(folder/'local-accepted.json'),frozen_groups,receipt['canvas'],
                    response_binding=evidence_binding(frozen_groups,receipt['canvas']))
                assert code==(folder/'GeneratedScreen.tsx').read_text()
                assert proof==read(folder/'COMPILE_PROOF.json')
                compiles.append({'model':model,'page':page,'same_source_bytes':True,'same_compile_proof':True,'normalization':normalization})
                if pre['valid'] and not matches:
                    try:
                        compile_validated(shallow,read(folder/'local-accepted.json'),pre['groups'],receipt['canvas'],
                            response_binding=evidence_binding(frozen_groups,receipt['canvas']))
                    except ContractError as exc:
                        assert exc.issues[0]['code']=='EVIDENCE_BINDING_MISMATCH'
                        compiles[-1]['stale_evidence_rejected']=True
                    else:raise AssertionError('stale local output was accepted under changed geometry')
            cell['saved_output_replay']='validated_against_original_evidence'
            cells.append(cell)
    # Completed/incomplete distinction uses saved official API envelopes, no API access.
    official=[]
    for f in (source/'gpt-5.6-terra').glob('page-*/calls/*.response.json'):
        response=read(f);text=response_text(response)
        official.append({'response_file':str(f),'status':response['status'],'text_chars':len(text)})
    after={str(p):sha(p) for p in source.rglob('*') if p.is_file()}
    assert before==after,'FROZEN_ARTIFACT_CHANGE'
    check_bindings()
    for p,h in bound.items():assert sha(Path(p))==h,p
    assert len(cells)==60 and len(compiles)==11
    for model in MODELS:assert sum(c['model']==model for c in cells)==20
    summary={'paid_api_requests':0,'network_disabled':True,'source_pages':20,'model_cells':60,
        'preserved_files':len(before),'external_binding_checks':len(bound),'original_artifacts_unchanged':True,
        'image_bindings_checked':len(images),'preflight_valid':sum(p['valid'] for p in preflights),
        'preflight_request_ready':sum(p['request_ready'] for p in preflights),
        'preflight_blocked_pages':[p['page'] for p in preflights if not p['valid']],
        'multibatch_budget_pending_pages':[p['page'] for p in preflights if p['valid'] and not p['request_ready']],
        'saved_stage_responses':len(stages),'stage_counts':dict(collections.Counter((s['stage']+('/valid' if s['valid'] else '/invalid')) for s in stages)),
        'identical_compiles':len(compiles),'saved_official_responses_checked':len(official),
        'gpt_request_drafts':len(drafts),'new_end_to_end_scores':None,
        'interpretation':'Offline component checks, not new generation or revised experiment success rates.'}
    for name,value in [('SUMMARY.json',summary),('PREFLIGHT.json',preflights),('STAGE_REPLAY.json',stages),
                       ('CELLS.json',cells),('COMPILE_REPLAY.json',compiles),('IMAGE_BINDINGS.json',images),
                       ('GPT_REQUEST_DRAFTS.json',drafts),('OFFICIAL_ENVELOPES.json',official)]:
        (dest/name).write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
    print(json.dumps(summary,ensure_ascii=False))


if __name__=='__main__':main()
