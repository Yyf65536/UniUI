"""One source-supported vertical translation of a single-child root track.

Keeps the tree, all leaf styles and child footprints immutable. This is an
offline candidate: render and full source-anchor validation are still required.
"""
from copy import deepcopy
import math
from viewport_v4.live import ocr_evidence
from .source_layout import bind_tree, union


def repair(local,entry,rendered):
    out=deepcopy(local);diag=rendered['diagnostics']
    geo={x['id']:x['box'] for x in diag['dslGeometry']};fragments={}
    for f in diag['dslTextFragments']:fragments.setdefault(f['id'],[]).extend(f['lineBoxes'])
    evidence=ocr_evidence(entry);boxes={g['id']:g['box'] for g in entry['preflight']['groups']}
    changes=[];solutions=[];skips=[]
    def descendants(n):return [n]+[v for c in n.get('children',[]) for v in descendants(c)]
    for group in out['locals']:
        gid=group['group_id'];root=group['root'];kids=root.get('children',[]);rs=root.get('style',{})
        if root['kind'] not in ('row','column') or len(kids)!=1:continue
        child=kids[0];cs=child.get('style',{})
        if child['kind'] not in ('row','column') or not child.get('children'):continue
        if any(cs.get(k,0) for k in ('flex','flexGrow','flexShrink','marginTop','marginBottom')):continue
        if 'flexBasis' in cs or isinstance(cs.get('height'),str):continue
        members=descendants(child);text=[n for n in members if n['kind']=='text']
        # Inputs and icons need separate source control/asset bindings; keep
        # their presence explicit rather than treating OCR as all UI evidence.
        if not text or any(n['id'] not in geo for n in members):continue
        bindings,_=bind_tree(child,evidence.get(gid,[]))
        if any(n['id'] not in bindings or not fragments.get(n['id']) for n in text):continue
        ids=[i for n in text for i in bindings[n['id']]['source_ocr_ids']]
        if len(ids)!=len(set(ids)):continue
        actual=[union(fragments[n['id']]) for n in text]
        source=[bindings[n['id']]['source_box'] for n in text]
        rb=geo.get(root['id']);cb=geo[child['id']]
        if rb is None:continue
        border=rs.get('borderWidth',0);top=max(rb[1]+border,boxes[gid][1]);bottom=min(rb[3]-border,boxes[gid][3])
        # Include descendants, not merely the wrapper: existing overflowing
        # content must not be hidden behind an apparently valid outer box.
        ymin=min(geo[n['id']][1] for n in members);ymax=max(geo[n['id']][3] for n in members)
        low=max(top-ymin,rb[1]+border-cb[1]);high=min(bottom-ymax,rb[3]-border-cb[3])
        if low>high:
            skips.append({'group':gid,'reason':'unchanged descendant heights exceed source ownership','required_height':ymax-ymin,'available_height':bottom-top});continue
        wanted=sum((s[1]+s[3]-a[1]-a[3])/2 for a,s in zip(actual,source))/len(text)
        # Resolve translation on the renderer's 1/64 CSS-pixel layout grid.
        # Check the same bounds after quantization; no enlarged tolerance.
        lo=math.ceil(low*64);hi=math.floor(high*64)
        if lo>hi:
            skips.append({'group':gid,'reason':'no layout-grid translation inside unchanged bounds'});continue
        dy=max(lo,min(hi,round(wanted*64)))/64;errors=[]
        for n,a,s in zip(text,actual,source):
            errors.append({'node':n['id'],'source':s,'actual':a,
                'center_error_y':abs((a[1]+a[3])/2+dy-(s[1]+s[3])/2),
                'edge_error_y':max(abs(a[1]+dy-s[1]),abs(a[3]+dy-s[3]))})
        if any(e['center_error_y']>8 or e['edge_error_y']>12 for e in errors):
            skips.append({'group':gid,'reason':'a common translation cannot satisfy unchanged source y thresholds','errors':errors});continue
        if abs(dy)<=1/64:continue
        def put(key,value):
            before=rs.get(key)
            if before!=value:
                changes.append({'group':gid,'node':root['id'],'field':key,'before_present':key in rs,'before':before,'after':value});rs[key]=value
        put('paddingTop',cb[1]+dy-rb[1]-border)
        put('paddingBottom',rb[3]-border-cb[3]-dy)
        # Preserve row cross-axis stretching: padding redistributes the same
        # measured track extent without changing its intrinsic/stretch height.
        if root['kind']=='column':put('justifyContent','flex-start')
        solutions.append({'group':gid,'node':child['id'],'translation_y':dy,'source_desired_translation_y':wanted,'layout_grid_css_px':1/64,
            'source_support':[bindings[n['id']] for n in text],'text_y_errors':errors,
            'child_width':cb[2]-cb[0],'child_height':cb[3]-cb[1],
            'control_asset_positions_require_render_and_source_review':True})
    restored=deepcopy(out)
    for item in restored['locals']:
        for c in reversed(changes):
            if item['root']['id']==c['node']:
                if c['before_present']:item['root']['style'][c['field']]=c['before']
                else:item['root']['style'].pop(c['field'])
    assert restored==local,'NON_ROOT_TRACK_MUTATION'
    return out,{'changes':changes,'solutions':solutions,'skips':skips,'exact_undo_pass':True,
        'new_api_calls':0,'no_font_content_child_width_height_or_order_changes':True,
        'acceptance_thresholds_unchanged':True,'requires_render_and_full_xy_anchor_validation':True,
        'not_in_frozen_study':True}
