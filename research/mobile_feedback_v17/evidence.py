"""Joint ordered OCR binding: distinct text leaves never share observations.

Unresolved ambiguity stays unbound. No generated positions or evaluation scores
enter matching. Hierarchical containers cannot steal a sibling's evidence.
"""
from difflib import SequenceMatcher
from functools import lru_cache
from viewport_v8.source_layout import norm, texts, union
from mobile_feedback_v10.evidence import bind as previous_bind


def bind(root, evidence):
    evidence=sorted(evidence,key=lambda x:(round(x['canonical_box'][1]/8),x['canonical_box'][0]))
    assert len({e['source_ocr_id'] for e in evidence})==len(evidence),'DUPLICATE_OCR_OBSERVATION_ID'
    leaves=[];descendants={}
    def collect(n):
        ids={n['id']}
        if n['kind']=='text':leaves.append(n)
        for c in n.get('children',[]):ids.update(collect(c))
        descendants[n['id']]=ids
        return ids
    collect(root)
    spans=[]
    for a in range(len(evidence)):
        for b in range(a+1,min(len(evidence),a+8)+1):
            key=norm(''.join(e['text'] for e in evidence[a:b]))
            if key:spans.append((a,b,key))
    candidates=[]
    for n in leaves:
        key=norm(n['text']);exact=[(a,b,1000) for a,b,t in spans if key and t==key];fuzzy=[]
        if not exact and len(key)>=8:
            for a,b,target in spans:
                score=SequenceMatcher(None,key,target,autojunk=False).ratio()
                if score>=.90:fuzzy.append((a,b,round(score*1000)))
            scores=sorted({s for a,b,s in fuzzy},reverse=True)
            if len(scores)>1 and scores[0]-scores[1]<80:fuzzy=[]
            if fuzzy:fuzzy=[x for x in fuzzy if x[2]==scores[0]]
        candidates.append(exact or fuzzy)
    @lru_cache(None)
    def best(i,pos):
        if i==len(leaves):return (0,0)
        score=best(i+1,pos)
        for a,b,s in candidates[i]:
            if a>=pos:
                count,total=best(i+1,b);score=max(score,(count+1,total+s))
        return score
    # Explore the optimal DAG, not exponentially many complete assignments.
    choices=[set() for _ in leaves];pending=[(0,0)];visited=set()
    while pending:
        i,pos=pending.pop()
        if i==len(leaves) or (i,pos) in visited:continue
        visited.add((i,pos));score=best(i,pos)
        if best(i+1,pos)==score:
            choices[i].add(None);pending.append((i+1,pos))
        for a,b,s in candidates[i]:
            if a>=pos:
                count,total=best(i+1,b)
                if (count+1,total+s)==score:
                    choices[i].add((a,b));pending.append((i+1,b))
    bindings={}
    for n,options in zip(leaves,choices):
        if len(options)!=1 or None in options:continue
        a,b=next(iter(options));seq=evidence[a:b]
        bindings[n['id']]=dict(source_box=union([x['canonical_box'] for x in seq]),
            source_ocr_ids=[x['source_ocr_id'] for x in seq],
            method='unique ordered injective text correspondence',text_unchanged=True)
    leaf_bindings=dict(bindings);used=[i for b in leaf_bindings.values() for i in b['source_ocr_ids']]
    assert len(used)==len(set(used)),'OCR_LEAF_OWNERSHIP_COLLISION'
    old=previous_bind(root,evidence)
    def rebuild(n):
        children=n.get('children',[])
        for c in children:rebuild(c)
        if not children:return
        visible=[c for c in children if texts(c)]
        if visible and all(c['id'] in bindings for c in visible):
            bs=[bindings[c['id']] for c in visible];ids=[i for b in bs for i in b['source_ocr_ids']]
            if len(ids)==len(set(ids)):
                bindings[n['id']]=dict(source_box=union([b['source_box'] for b in bs]),source_ocr_ids=ids,method='union of injective descendant correspondences')
                return
        # Merged paragraph OCR may lack separate leaf boxes. Allow a unique
        # subtree match only if it cannot consume another subtree's anchor.
        candidate=old.get(n['id'])
        if candidate:
            own=set(candidate['source_ocr_ids']);subtree=descendants[n['id']]
            inside={v for k,b in leaf_bindings.items() if k in subtree for v in b['source_ocr_ids']}
            outside={v for k,b in leaf_bindings.items() if k not in subtree for v in b['source_ocr_ids']}
            if inside<=own and not own&outside:bindings[n['id']]=dict(candidate,method='merged subtree with exclusive OCR ownership')
    rebuild(root)
    conflicts=set();items=list(bindings.items())
    for i,(a,ba) in enumerate(items):
        for b,bb in items[i+1:]:
            if a not in descendants[b] and b not in descendants[a] and set(ba['source_ocr_ids'])&set(bb['source_ocr_ids']):conflicts.update([a,b])
    for k in conflicts:bindings.pop(k,None)
    return bindings
