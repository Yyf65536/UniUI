"""Source-bound spacing of a column's intact content rows after a fixed header.

Only container marginTop changes. Child footprints, header, padding, fonts,
actions and ownership remain fixed. No page/model branches or score selection.
"""
from copy import deepcopy
import math
from viewport_v4.live import ocr_evidence
from .source_layout import bind_tree, union
from .source_row_tracks_v2 import project_lefts


def repair(local, entry, rendered, gate):
    out=deepcopy(local);diag=rendered['diagnostics']
    geo={x['id']:x['box'] for x in diag['dslGeometry']};fragments={}
    for f in diag['dslTextFragments']:fragments.setdefault(f['id'],[]).extend(f['lineBoxes'])
    evidence=ocr_evidence(entry);boxes={g['id']:g['box'] for g in entry['preflight']['groups']}
    bad={e.get('group') for e in gate['issues'] if e.get('code') in ('NODE_OUTSIDE_OWNERSHIP','GLYPH_OUTSIDE_OWNERSHIP')}
    changes=[];solutions=[];skips=[]
    def ids(n):return ([n['id']] if n['kind']=='text' else [])+[i for c in n.get('children',[]) for i in ids(c)]
    def numeric(v):return type(v) in (int,float) and math.isfinite(v) and v>=0
    for group in out['locals']:
        gid=group['group_id'];root=group['root'];kids=root.get('children',[]);style=root.get('style',{})
        eligible=(gid in bad and root['kind']=='column' and len(kids)>=3 and kids[0]['kind']=='text'
                  and style.get('justifyContent','flex-start')=='flex-start' and not style.get('gap',0)
                  and style.get('flexWrap','nowrap')=='nowrap' and root['id'] in geo
                  and all(c['id'] in geo and not c.get('style',{}).get('marginBottom',0) for c in kids)
                  and all(c['kind'] in ('row','column','button') and c.get('children')
                          and not any(k in c.get('style',{}) for k in ('flex','flexGrow','flexShrink','flexBasis','minHeight','maxHeight'))
                          and not isinstance(c.get('style',{}).get('height'),str)
                          and numeric(c.get('style',{}).get('marginTop',0)) for c in kids[1:]))
        if not eligible:continue
        bindings,_=bind_tree(root,evidence.get(gid,[]))
        if not all(c['id'] in bindings for c in kids):
            skips.append({'group':gid,'reason':'missing unique source subtree binding'});continue
        bounds=[bindings[c['id']] for c in kids];source_ids=[i for b in bounds for i in b['source_ocr_ids']]
        # Axis is already declared column: left-aligned headings and centered
        # footer buttons need not overlap horizontally. Require source order
        # and separated vertical spans; never infer a new axis here.
        source_boxes=[b['source_box'] for b in bounds]
        if len(source_ids)!=len(set(source_ids)) or not all(a[3]<=b[1]+1 for a,b in zip(source_boxes,source_boxes[1:])):
            skips.append({'group':gid,'reason':'source order or bindings are ambiguous'});continue
        actual=[]
        for c in kids:
            text_ids=ids(c)
            if not text_ids or any(not fragments.get(i) for i in text_ids):break
            actual.append(union([b for i in text_ids for b in fragments[i]]))
        if len(actual)!=len(kids):continue
        header=geo[kids[0]['id']];parent=geo[root['id']];border=style.get('borderWidth',0)
        pad=style.get('paddingBottom',style.get('padding',0))
        if not numeric(border) or not numeric(pad):continue
        lower=math.ceil(max(header[3],boxes[gid][1])*64)/64
        upper=math.floor(min(parent[3]-border-pad,boxes[gid][3])*64)/64
        heights=[geo[c['id']][3]-geo[c['id']][1] for c in kids[1:]]
        desired=[geo[c['id']][1]+(b['source_box'][1]+b['source_box'][3]-a[1]-a[3])/2
                 for c,b,a in zip(kids[1:],bounds[1:],actual[1:])]
        tops=project_lefts(desired,heights,lower,upper)
        if tops is None:
            skips.append({'group':gid,'reason':'unchanged child heights cannot fit available suffix','heights':heights,'bounds_y':[lower,upper]});continue
        tops=[round(t*64)/64 for t in tops]
        if tops[0]<lower or tops[-1]+heights[-1]>upper or any(a+h>b for a,h,b in zip(tops,heights,tops[1:])):
            skips.append({'group':gid,'reason':'quantized allocation violates unchanged capacity'});continue
        errors=[]
        for c,b,a,y in zip(kids[1:],bounds[1:],actual[1:],tops):
            dy=y-geo[c['id']][1];s=b['source_box'];translated=[a[1]+dy,a[3]+dy]
            errors.append({'node':c['id'],'translated_text_y':translated,'source_box':s,
                           'center_error_y':abs(sum(translated)-s[1]-s[3])/2,
                           'edge_error_y':max(abs(translated[0]-s[1]),abs(translated[1]-s[3]))})
        if any(e['center_error_y']>8 or e['edge_error_y']>12 for e in errors):
            skips.append({'group':gid,'reason':'source position gates cannot be met with current footprints','errors':errors});continue
        if max(abs(y-geo[c['id']][1]) for y,c in zip(tops,kids[1:]))<=1/64:continue
        previous=header[3]
        for child,y,h in zip(kids[1:],tops,heights):
            s=child['style'];value=y-previous
            if s.get('marginTop',0)!=value:
                changes.append({'group':gid,'node':child['id'],'field':'marginTop','before_present':'marginTop' in s,
                                'before':s.get('marginTop'),'after':value})
                s['marginTop']=value
            previous=y+h
        solutions.append({'group':gid,'source_support':bounds,'header_unchanged':kids[0]['id'],
                          'child_ids':[c['id'] for c in kids[1:]],'unchanged_heights':heights,
                          'source_desired_tops':desired,'projected_tops':tops,'vertical_source_errors':errors,
                          'capacity_bounds_y':[lower,upper],'actual_rerender_required':True})
    restored=deepcopy(out)
    def undo(n):
        for c in reversed(changes):
            if c['node']==n['id']:
                if c['before_present']:n['style'][c['field']]=c['before']
                else:n['style'].pop(c['field'])
        for child in n.get('children',[]):undo(child)
    for g in restored['locals']:undo(g['root'])
    assert restored==local,'NON_MARGIN_TOP_MUTATION'
    return out,{'changes':changes,'solutions':solutions,'skips':skips,'new_api_calls':0,
                'source_and_geometry_thresholds_unchanged':True,'all_leaf_styles_content_actions_order_preserved':True,
                'selection':'single bounded source-center projection, no metric or first-pass selection',
                'whole_page_acceptance':None}
