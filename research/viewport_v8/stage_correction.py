"""One correction of each saved stage4 failure; immutable prefix accounting."""
import fcntl, os, json, traceback
from pathlib import Path
from viewport_v4.common import ROOT, read, save, sha, now
from viewport_v3.errors import parse_json
from viewport_v7.deepseek_client_confirmed import Client
from .producer_v4 import request
from .diagnostics_v3 import validate
from .replay import OUT

GUIDANCE = '''Preserve all existing node IDs, real text, actions, typography, input values/placeholders and artwork footprints. Do not discard a visible divider to satisfy the style whitelist.
There is ONE flat nodes array per group. Keep parent references; remove the unsupported empty nodes attribute from a node, retaining all actual children by their parent links.
A zero borderTopWidth with no positive uniform border is a no-op and need not be emitted. For a NONZERO top border, use the existing DSL primitives: a single full-width column child containing a separator of the SAME height and color followed by a row containing the original navigation children. Keep all original nodes/roles/actions and their order, add only the wrapper/row/separator nodes necessary for that representation. The shallow root direction stays unchanged; it may contain this single column. Allocate within the same source ownership without reducing fonts, clipping, changing image footprints or deleting content. No unknown style keys or empty containers.'''


def preservation(before, after):
    errors=[]
    for gid, old in before['groups'].items():
        new=after.get('groups',{}).get(gid,{})
        old_nodes={n['id']:n for n in old['nodes']};new_nodes={n['id']:n for n in new.get('nodes',[])}
        if not old_nodes.keys()<=new_nodes.keys():errors.append({'group':gid,'reason':'original node missing'})
        for ident,a in old_nodes.items():
            if ident not in new_nodes:continue
            b=new_nodes[ident]
            for key,value in a.items():
                if key not in ('style','parent','nodes','children') and b.get(key)!=value:
                    errors.append({'group':gid,'node':ident,'field':key,'reason':'semantic payload changed'})
            if a['kind'] not in ('row','column','button') and a['style']!=b.get('style'):
                errors.append({'group':gid,'node':ident,'reason':'leaf typography or footprint style changed'})
            if a['parent']!='root' and b.get('parent')!=a['parent']:
                errors.append({'group':gid,'node':ident,'reason':'existing nested parent changed'})
        new_original_order=[n['id'] for n in new.get('nodes',[]) if n['id'] in old_nodes]
        if new_original_order!=[n['id'] for n in old['nodes']]:errors.append({'group':gid,'reason':'original array order changed'})
        additions=[n for n in new.get('nodes',[]) if n['id'] not in old_nodes]
        if any(n['kind'] not in ('row','column','separator') for n in additions):
            errors.append({'group':gid,'reason':'new semantic content instead of structural border representation'})
        border=old.get('style',{}).get('borderTopWidth',0)
        if type(border) in (int,float) and border>0:
            color=old['style'].get('borderColor')
            if not any(n['kind']=='separator' and n['style'].get('height')==border and
                       n['style'].get('backgroundColor')==color for n in additions):
                errors.append({'group':gid,'reason':'original nonzero border not preserved as same-height/color separator'})
    return {'valid':not errors,'issues':errors,'original_node_payloads_and_leaf_styles_preserved':not errors}


def paths(model):
    assert model in ('glm-5.3-flash','deepseek-v4.1-flash')
    return OUT/('stage-development-4-'+model),OUT/('stage-correction-5-'+model)


def prepare(model):
    parent,n=paths(model);assert read(parent/'PROGRESS.json')['status']=='completed'
    assert not (parent/'STOP.json').exists()
    n.mkdir(exist_ok=False)
    for name in ['SOURCES.json','PLANS.json','requests.jsonl']:
        (n/name).write_bytes((parent/name).read_bytes())
    source=parent/'page-2-local-06';assert not read(source/'RESULT.json')['pipeline_valid']
    files=list((ROOT/'research').glob('viewport_v*/*.py'))+[n/'SOURCES.json',n/'PLANS.json',
        source/'v1.txt',source/'RESULT.json',parent/'requests.jsonl',ROOT/'src/uniui/llm.py',ROOT/'scripts/local_pilot.py']
    for p in read(parent/'FREEZE.json'):
        if Path(p).is_file():files.append(Path(p))
    save(n/'FREEZE.json',{str(p):sha(p) for p in files})
    save(n/'PROTOCOL.json',{'created':now(),'model':model,'parent':str(parent),'scope':'one explicit correction of failed page2 local6 only; no full-page first-pass claim',
        'physical_cap_including_parent':4,'parent_physical_requests':2,'structural_corrections_for_this_initial_response':1,
        'sdk_retries':0,'max_output_tokens':16384,'length_retry':False,'transport_attempts_max':3,'backoff_seconds':[5,15],
        'other_provider_error':'stop and preserve','prior_protocol_preserved':True,
        'change':'versioned continuation allows one correction where parent probe intentionally evaluated initial responses only',
        'ledger_prefix_sha256':sha(parent/'requests.jsonl'),'ledger_prefix_bytes':(parent/'requests.jsonl').stat().st_size,
        'strict_canonical_schema_and_render_constraints_unchanged':True,'no_deterministic_unknown_field_stripping':True,
        'require_semantic_and_leaf_style_preservation':True})
    save(n/'PROGRESS.json',{'status':'prepared','pid':None})


def run(model):
    parent,n=paths(model)
    with (n/'process.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        assert all(sha(p)==h for p,h in read(n/'FREEZE.json').items())
        progress=read(n/'PROGRESS.json');assert progress['status']=='prepared'
        progress.update(status='running',pid=os.getpid());save(n/'PROGRESS.json',progress)
        client=None
        try:
            entry=read(n/'SOURCES.json')['2'];groups=entry['preflight']['groups'][15:18]
            sh=read(n/'PLANS.json')['2']['shallow'];ids={g['id'] for g in groups}
            sh=dict(sh,groups=[g for g in sh['groups'] if g['id'] in ids])
            old=read(parent/'page-2-local-06/v1.txt');errors=read(parent/'page-2-local-06/RESULT.json')['issues']
            images=[('canonical application viewport',Path(entry['receipt']['reference']))]+[(g['id']+' canonical crop',parent/'page-2-local-06'/(g['id']+'.png')) for g in groups]
            body,bindings=request(model,'local',entry,groups,images,sh,repair={'previous_output':old,'errors':errors})
            body['input'][0]['content'].append({'type':'input_text','text':GUIDANCE})
            client=Client(n,model,cap=4);text,_=client.call('p2-local6-v2',body,bindings)
            (n/'v2.txt').write_text(text);value,errors=parse_json(text,'local')
            result={'pipeline_valid':False,'issues':errors}
            if not errors:
                result=validate(value,groups,sh,entry)
                if result['pipeline_valid']:
                    result['preservation']=preservation(old,value)
                    result['eligible_for_composition']=result['preservation']['valid']
            save(n/'RESULT.json',result);progress.update(status='completed',pipeline_valid=result['pipeline_valid'],eligible_for_composition=result.get('eligible_for_composition',False))
            assert all(sha(p)==h for p,h in read(n/'FREEZE.json').items())
        except Exception as error:
            progress.update(status='stopped',error=type(error).__name__+':'+str(error));save(n/'LOCAL_STOP.json',{'error':progress['error'],'traceback':traceback.format_exc()});raise
        finally:
            if client:client.close()
            progress['pid']=None;save(n/'PROGRESS.json',progress)
        print(model,progress,flush=True)


if __name__=='__main__':
    import sys
    action,model=sys.argv[1:];{'prepare':prepare,'run':run}[action](model)
