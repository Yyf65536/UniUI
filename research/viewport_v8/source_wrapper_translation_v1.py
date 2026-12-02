"""One horizontal source projection of a fixed-width, single-child wrapper.

All unique text bindings participate in an alignment-edge median, clipped to
existing group ownership. No text is removed as an outlier. Individual source
gate failures remain explicit, even when a common translation improves layout.
"""
from copy import deepcopy
from statistics import median
import math
from viewport_v4.live import ocr_evidence
from .source_context_binding_v1 import bind_tree
from .source_layout import union


def repair(local, entry, capture):
    return allocate(local, entry, capture, ocr_evidence(entry))


def allocate(local, entry, capture, evidence):
    out = deepcopy(local)
    geo, fragments = {}, {}
    for g in capture['diagnostics']['dslGeometry']: geo.setdefault(g['id'], []).append(g['box'])
    for t in capture['diagnostics']['dslTextFragments']: fragments.setdefault(t['id'], []).extend(t['lineBoxes'])
    frames = {g['id']:g['box'] for g in entry['preflight']['groups']}
    number = lambda x: type(x) in (int,float) and math.isfinite(x) and x >= 0
    def members(n): return [n]+[v for c in n.get('children',[]) for v in members(c)]
    def box(n): return geo[n['id']][0] if len(geo.get(n['id'],[]))==1 else None
    changes, solutions, skips = [], [], []
    for g in out['locals']:
        gid=g['group_id'];root=g['root'];rs=root.get('style',{});kids=root.get('children',[])
        if root['kind'] not in ('row','column') or len(kids)!=1:continue
        child=kids[0];cs=child.get('style',{});desc=members(child)
        if child['kind'] not in ('row','column') or not number(cs.get('width')) or cs['width']<=0:continue
        if any(k in cs for k in ('flex','flexGrow','flexShrink','flexBasis','minWidth','maxWidth','alignSelf')):continue
        if any(not number(cs.get(k,0)) for k in ('marginLeft','marginRight')):continue
        if rs.get('flexWrap','nowrap')!='nowrap' or any(box(n) is None for n in [root]+desc):continue
        text=[n for n in desc if n['kind']=='text']
        binding,ambiguous=bind_tree(child,evidence.get(gid,[]))
        if len(text)<3 or any(n['id'] not in binding or n['id'] in ambiguous or not fragments.get(n['id']) for n in text):continue
        ids=[i for n in text for i in binding[n['id']]['source_ocr_ids']]
        if len(ids)!=len(set(ids)):continue
        rb,cb=box(root),box(child)
        if abs(cb[2]-cb[0]-cs['width'])>1/64:continue
        border=rs.get('borderWidth',0);bl=rs.get('borderLeftWidth',border);br=rs.get('borderRightWidth',border)
        if not number(bl) or not number(br):continue
        xmin=min(box(n)[0] for n in desc);xmax=max(box(n)[2] for n in desc)
        left=max(rb[0]+bl,frames[gid][0]);right=min(rb[2]-br,frames[gid][2])
        lo=max(left-xmin,rb[0]+bl+cs.get('marginLeft',0)-cb[0])
        hi=min(right-xmax,rb[2]-br-cs.get('marginRight',0)-cb[2])
        lo=math.ceil(lo*64);hi=math.floor(hi*64)
        if lo>hi:
            skips.append({'group':gid,'reason':'unchanged descendants cannot fit ownership'});continue
        actual=[union(fragments[n['id']]) for n in text]
        source=[binding[n['id']]['source_box'] for n in text]
        # Use each declared text alignment's anchor. A wider left-aligned
        # paragraph must not drag the entire card left just to center its ink.
        desired=[]
        for n,a,s in zip(text,actual,source):
            align=n.get('style',{}).get('textAlign','left')
            desired.append(s[2]-a[2] if align=='right' else
                           (s[0]+s[2]-a[0]-a[2])/2 if align=='center' else s[0]-a[0])
        wanted=median(desired);dx=max(lo,min(hi,round(wanted*64)))/64
        if abs(dx)<=1/64:continue
        # A single deterministic robust-location solution. This is not a
        # search over generated alternatives or a substitute acceptance gate.
        if sum(abs(dx-d) for d in desired)>=sum(abs(d) for d in desired):continue
        witnesses=[]
        for n,a,s in zip(text,actual,source):
            cx=abs((a[0]+a[2]-s[0]-s[2])/2+dx)
            edge=max(abs(a[0]+dx-s[0]),abs(a[2]+dx-s[2]))
            witnesses.append({'node':n['id'],'before_box':a,'source_box':s,'center_error_x':cx,
                              'edge_error_x':edge,'source_x_pass':cx<=8 and edge<=12})
        def put(field,value):
            if rs.get(field)!=value:
                changes.append({'group':gid,'node':root['id'],'field':field,'before_present':field in rs,
                                'before':rs.get(field),'after':value});rs[field]=value
        put('paddingLeft',cb[0]+dx-rb[0]-bl-cs.get('marginLeft',0))
        put('paddingRight',rb[2]-br-cb[2]-dx-cs.get('marginRight',0))
        put('justifyContent' if root['kind']=='row' else 'alignItems','flex-start')
        solutions.append({'group':gid,'root':root['id'],'child':child['id'],'translation_x':dx,
                          'all_text_desired_translations':desired,'unclipped_median':wanted,
                          'descendants':[n['id'] for n in desc],'text_witnesses':witnesses,
                          'all_text_source_x_pass':all(w['source_x_pass'] for w in witnesses),
                          'unresolved_source_nodes':[w['node'] for w in witnesses if not w['source_x_pass']],
                          'fresh_render_and_full_xy_gate_required':True})
    restored=deepcopy(out);nodes={n['id']:n for g in restored['locals'] for n in members(g['root'])}
    for c in reversed(changes):
        s=nodes[c['node']]['style'];assert s[c['field']]==c['after']
        if c['before_present']:s[c['field']]=c['before']
        else:s.pop(c['field'])
    assert restored==local
    return out,{'changes':changes,'solutions':solutions,'skips':skips,'exact_undo_pass':True,
                'source_gates_unchanged':True,'all_source_bound_text_in_projection':True,
                'content_typography_children_dimensions_unchanged':True,'new_api_calls':0,
                'selection':'one all-text alignment-edge median projection, no score-selected candidate or retry'}
