"""Conservative source-text evidence for layout orientation and position.

Only unique exact semantic text matches are bound. No nearest-box matching,
render-score selection, page IDs, or model-specific branches are used.
"""
from copy import deepcopy
import unicodedata
from viewport_v4.live import ocr_evidence

def norm(s):return ''.join(c for c in unicodedata.normalize('NFKC',s) if c.isalnum()).lower()
def union(bs):return [min(b[0] for b in bs),min(b[1] for b in bs),max(b[2] for b in bs),max(b[3] for b in bs)]
def texts(n):
    return ([n['text']] if n['kind']=='text' else [])+[t for c in n.get('children',[]) for t in texts(c)]

def bind_tree(root,evidence):
    # OCR reading order is retained. Adjacent source spans can bind a single
    # multiline paragraph; exact subtree text can bind a merged OCR headline.
    spans={}
    for i in range(len(evidence)):
        for j in range(i+1,min(len(evidence),i+8)+1):
            seq=evidence[i:j];key=norm(''.join(x['text'] for x in seq))
            if key:spans.setdefault(key,[]).append(seq)
    bindings={};ambiguous=[]
    def walk(n):
        for c in n.get('children',[]):walk(c)
        key=norm(''.join(texts(n)));matches=spans.get(key,[])
        if len(matches)==1:
            seq=matches[0];bindings[n['id']]={'source_box':union([s['canonical_box'] for s in seq]),'source_ocr_ids':[s['source_ocr_id'] for s in seq],'method':'unique exact subtree text'}
        elif len(matches)>1:ambiguous.append(n['id'])
        elif n.get('children'):
            visible=[c for c in n['children'] if texts(c)]
            if visible and all(c['id'] in bindings for c in visible):
                bs=[bindings[c['id']] for c in visible];ids=[i for b in bs for i in b['source_ocr_ids']]
                if len(ids)==len(set(ids)):
                    bindings[n['id']]={'source_box':union([b['source_box'] for b in bs]),'source_ocr_ids':ids,'method':'union of independently bound descendant text'}
    walk(root);return bindings,ambiguous

def direction(boxes):
    # All branches must agree with source order, be separated on the main
    # axis and overlap on the cross axis. Ambiguous grids remain unchanged.
    valid=[]
    for axis,kind in [(0,'row'),(1,'column')]:
        cross=1-axis
        separated=all(a[axis+2]<=b[axis]+1 for a,b in zip(boxes,boxes[1:]))
        overlap=min(b[cross+2] for b in boxes)>max(b[cross] for b in boxes)
        if separated and overlap:valid.append(kind)
    return valid[0] if len(valid)==1 else None

def repair(shallow,local,entry):
    sh=deepcopy(shallow);out=deepcopy(local);evidence=ocr_evidence(entry);changes=[];diagnostics=[]
    plans={g['id']:g for g in sh['groups']}
    for group in out['locals']:
        gid=group['group_id'];bindings,ambiguous=bind_tree(group['root'],evidence.get(gid,[]))
        diagnostics.append({'group':gid,'bindings':bindings,'ambiguous':ambiguous})
        def walk(n,path):
            kids=n.get('children',[])
            if n['kind'] in ('row','column') and len(kids)>=2 and all(c['id'] in bindings for c in kids):
                bs=[bindings[c['id']] for c in kids];ids=[i for b in bs for i in b['source_ocr_ids']]
                wanted=direction([b['source_box'] for b in bs]) if len(ids)==len(set(ids)) else None
                if wanted and wanted!=n['kind']:
                    changes.append({'group':gid,'node':n['id'],'path':path+'/kind','before':n['kind'],'after':wanted,'source_support':bs})
                    n['kind']=wanted
                    if path=='/root':plans[gid]['layout']=wanted
            for i,c in enumerate(kids):walk(c,path+f'/children/{i}')
        walk(group['root'],'/root')
    # All payloads, styles, node identity and child order must be byte-equivalent
    # after undoing only the recorded row/column changes.
    restored=deepcopy(out)
    for change in changes:
        g=next(x for x in restored['locals'] if x['group_id']==change['group']);node=g
        parts=change['path'].strip('/').split('/')
        for part in parts[:-1]:node=node[int(part)] if isinstance(node,list) else node[part]
        assert node['kind']==change['after'];node['kind']=change['before']
    assert restored==local,'UNRECORDED_CONTENT_CHANGE'
    return sh,out,{'changes':changes,'source_bindings':diagnostics,'all_other_content_styles_hierarchy_preserved':True,'requires_strict_revalidation':True}
