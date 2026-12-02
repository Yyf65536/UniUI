"""One source-bound container patch. No full-tree rewrite or image-score input."""
import json, math
from copy import deepcopy
from pathlib import Path
from viewport_v4.common import read,save,sha
from viewport_v4.live import ocr_evidence
from viewport_v8.source_layout import bind_tree,union
from viewport_v8.feedback_v5 import protected
from viewport_v3.errors import parse_json,ContractError
from viewport_v3_live.client import TerminalBatch
from mobile_paper20_v1.prompts import image
from .engine import available
from .pipeline import compile_checked

FIELDS=('paddingLeft','paddingRight','paddingTop','paddingBottom','marginLeft','marginRight','marginTop','marginBottom','gap')

def nodes(local):
    result={}
    def visit(n):
        assert n['id'] not in result,'DUPLICATE_CANONICAL_ID'
        result[n['id']]=n
        for c in n.get('children',[]):visit(c)
    for g in local['locals']:visit(g['root'])
    return result

def descendants(n):
    return {n['id']}|{i for c in n.get('children',[]) for i in descendants(c)}

def text_boxes(capture):
    values={}
    for row in capture['diagnostics']['dslTextFragments']:
        if row['lineBoxes']:values.setdefault(row['id'],[]).extend(row['lineBoxes'])
    return {k:union(v) for k,v in values.items()}

def distance(a,b):return sum(abs((a[i]+a[i+2]-b[i]-b[i+2])/2) for i in (0,1))

def diagnose(local,entry,capture):
    evidence=ocr_evidence(entry);actual=text_boxes(capture);matched={};candidates=[];allnodes=nodes(local)
    for group in local['locals']:
        bindings,_=bind_tree(group['root'],evidence.get(group['group_id'],[]))
        for ident,b in bindings.items():
            n=allnodes[ident]
            if n['kind']=='text' and ident in actual:matched[ident]=b['source_box']
            if not n.get('children'):continue
            ids=sorted(i for i in descendants(n) if i in actual and allnodes[i]['kind']=='text')
            if not ids or any(i not in bindings for i in ids):continue
            error=distance(union([actual[i] for i in ids]),b['source_box'])
            if error>3:
                fields=[k for k in FIELDS if n is not group['root'] or not k.startswith('margin')]
                candidates.append(dict(node=ident,group=group['group_id'],text_ids=ids,error=error,
                    source_box=b['source_box'],rendered_text_box=union([actual[i] for i in ids]),
                    style=n['style'],allowed_fields=fields,subtree_ids=sorted(descendants(n))))
    # Deepest disjoint containers first, deterministic order; max6 targets.
    targets=[];owned=set()
    for c in sorted(candidates,key=lambda c:(len(c['subtree_ids']),c['node'])):
        if not owned.intersection(c['subtree_ids']):
            targets.append(c);owned.update(c['subtree_ids'])
        if len(targets)==6:break
    return dict(targets=targets,source_text_boxes=matched,trigger='unique source-bound text center L1 >3px; deepest disjoint container, max6',image_scores_used=False)

def apply_patch(local,value,diagnostic):
    if not isinstance(value,dict) or set(value)!={'patches'} or not isinstance(value['patches'],list) or len(value['patches'])>16:
        raise ValueError('PATCH_ENVELOPE')
    out=deepcopy(local);index=nodes(out);targets={t['node']:t for t in diagnostic['targets']};seen=set()
    for op in value['patches']:
        if not isinstance(op,dict) or set(op)!={'node','field','before','after'}:raise ValueError('PATCH_FIELDS')
        ident,key=op['node'],op['field']
        if ident not in targets or key not in targets[ident]['allowed_fields']:raise ValueError('PATCH_OUTSIDE_DIAGNOSED_TARGET')
        if (ident,key) in seen:raise ValueError('DUPLICATE_PATCH')
        seen.add((ident,key));style=index[ident]['style'];old=style.get(key)
        if op['before']!=old:raise ValueError('STALE_PATCH')
        new=op['after']
        if type(new) not in (int,float) or not math.isfinite(new) or not 0<=new<=48:raise ValueError('PATCH_RANGE')
        default=style.get('padding',0) if key.startswith('padding') else 0
        if type(old if old is not None else default) not in (int,float):raise ValueError('NONNUMERIC_OLD_STYLE')
        if abs(new-(old if old is not None else default))>24:raise ValueError('PATCH_DELTA')
        if new==old:raise ValueError('NOOP_PATCH_OPERATION')
        style[key]=new
    assert protected(out)==protected(local),'CONTENT_TREE_ACTION_OR_LEAF_STYLE_CHANGED'
    return out

def runtime_accept(before,after,gate_before,gate_after,diagnostic,value):
    old=text_boxes(before);new=text_boxes(after)
    issues=lambda g:{json.dumps(v,sort_keys=True) for v in g['issues']}
    # Existing failures are never hidden; compare stable code/node/group identities.
    keys=lambda g:{(v.get('code'),v.get('node'),v.get('group'),v.get('id')) for v in g['issues']}
    if not issues(gate_after)<=issues(gate_before):return False,'NEW_OR_CHANGED_GEOMETRY_ISSUE'
    if set(old)!=set(new):return False,'RENDERED_TEXT_ID_SET_CHANGED'
    changed={op['node'] for op in value['patches']}
    affected={i for t in diagnostic['targets'] if t['node'] in changed for i in t['subtree_ids']}
    affected |= {'uniui-checkbox-mark::'+i for i in affected}
    for ident,box in old.items():
        if ident not in affected and max(abs(a-b) for a,b in zip(box,new[ident]))>1:return False,'UNAFFECTED_TEXT_MOVED'
    errors=[]
    for ident,source in diagnostic['source_text_boxes'].items():
        a,b=distance(old[ident],source),distance(new[ident],source)
        if b>a+1:return False,'SOURCE_BOUND_TEXT_POSITION_REGRESSED'
        if ident in affected:errors.append((a,b))
    if not errors or sum(a-b for a,b in errors)<1:return False,'DIAGNOSED_POSITION_NOT_IMPROVED'
    return True,'SOURCE_POSITION_IMPROVED_WITH_INVARIANTS'

def revise(client,model,page,entry,source,dest,emitter):
    source,dest=Path(source),Path(dest);dest.mkdir(parents=True,exist_ok=True);receipt=dest/'RESULT.json'
    if receipt.exists():return read(receipt)
    shallow,local=read(source/'shallow.json'),read(source/'local.json');capture=read(source/'render/GeneratedScreen.json')
    diagnostic=diagnose(local,entry,capture);save(dest/'TARGETS.json',diagnostic)
    result=dict(folder=str(source),feedback_accepted=False,feedback_eligible=bool(diagnostic['targets']),reason='NO_UNAMBIGUOUS_POSITION_TARGET',image_score_selection=False)
    if not diagnostic['targets']:save(receipt,result);return result
    prompt=('Return only {"patches":[{"node":ID,"field":FIELD,"before":OLD_OR_NULL,"after":NUMBER}]}. '
        'One local layout revision. Use only listed target containers and allowed fields; max16 edits. '
        'All text, typography, child order, IDs, interactions and untouched nodes must remain exact. '
        'Only change spacing to correct the diagnosed source/render displacement. Numeric values 0..48; each change at most24px. '
        'Do not change widths/heights, shrink text, remove content, clip or recreate the page. Return empty patches if no defensible fix. '
        'Padding moves children; margins can move later siblings, which must not regress. TARGETS='+json.dumps(diagnostic)+'\nFIXED_TREE='+json.dumps(local))
    blocks=[dict(type='input_text',text=prompt)];bindings=[]
    for label,path in [('cropped source application viewport',Path(entry['receipt']['reference'])),('current application render',source/'render/GeneratedScreen.png')]:
        b,i=image(path,label);blocks+=b;bindings.append(i)
    op=dict(type='object',properties=dict(node={'type':'string'},field={'type':'string','enum':list(FIELDS)},before={'type':['number','null']},after={'type':'number','minimum':0,'maximum':48}),required=['node','field','before','after'],additionalProperties=False)
    schema=dict(type='object',properties={'patches':{'type':'array','items':op,'maxItems':16}},required=['patches'],additionalProperties=False)
    body=dict(model=model,input=[dict(role='user',content=blocks)],reasoning={'effort':'low'},max_output_tokens=32768,store=False,text={'format':dict(type='json_schema',name='local_patch',strict=True,schema=schema)})
    text,_=client.call(f'p{page}-position-patch-v1',body,bindings);(dest/'response.txt').write_text(text)
    value,errors=parse_json(text,'local_patch');save(dest/'PATCH.json',dict(value=value,parse_errors=errors))
    try:
        if errors:raise ValueError('PATCH_JSON_PARSE')
        revised=apply_patch(local,value,diagnostic)
        if revised==local:result['reason']='MODEL_NOOP'
        else:
            compile_checked(shallow,revised,entry)
            folder=dest/'candidate';emitter(folder,shallow,revised,entry)
            good,reason=runtime_accept(capture,read(folder/'render/GeneratedScreen.json'),read(source/'STRONG_GATE.json'),read(folder/'STRONG_GATE.json'),diagnostic,value)
            result.update(feedback_accepted=good,reason=reason,candidate_folder=str(folder))
            if good:result['folder']=str(folder)
    except (ValueError,ContractError,RuntimeError) as exc:result['reason']='PATCH_REJECTED:'+str(exc)
    save(receipt,result);return result
