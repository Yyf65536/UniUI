"""Prospective nested-row gutters from unique source text and fixed footprints.

Bounded isotonic projection minimizes horizontal source-center displacement
subject to nonoverlap and unchanged measured child widths. Source text must
remain within the original horizontal8px center/12px edge gates. No font,
content, leaf style, node order, source ownership or absolute positioning edits.
"""
from copy import deepcopy
from .source_layout import bind_tree, union, direction
from viewport_v4.live import ocr_evidence


def project_lefts(desired,widths,left,right):
    """Equal-weight least squares projection of left edges; None if infeasible."""
    if not widths or any(w<=0 for w in widths) or sum(widths)>right-left:return None
    offsets=[];offset=0
    for width in widths:offsets.append(offset);offset+=width
    blocks=[]
    for i,(value,prefix) in enumerate(zip(desired,offsets)):
        blocks.append([value-prefix,1,[i]])
        while len(blocks)>1 and blocks[-2][0]/blocks[-2][1]>blocks[-1][0]/blocks[-1][1]:
            b=blocks.pop();a=blocks.pop();blocks.append([a[0]+b[0],a[1]+b[1],a[2]+b[2]])
    result=[None]*len(widths);upper=right-sum(widths)
    for total,n,indices in blocks:
        value=max(left,min(upper,total/n))
        for i in indices:result[i]=value+offsets[i]
    return result


def repair(local,entry,rendered):
    out=deepcopy(local);diag=rendered['diagnostics'];geo={x['id']:x['box'] for x in diag['dslGeometry']}
    fragments={}
    for f in diag['dslTextFragments']:fragments.setdefault(f['id'],[]).extend(f['lineBoxes'])
    evidence=ocr_evidence(entry);changes=[];skips=[];solutions=[]
    boxes={g['id']:g['box'] for g in entry['preflight']['groups']}
    def axis(n):return n.get('layout') if n['kind']=='button' else n['kind']
    def textids(n):return ([n['id']] if n['kind']=='text' else [])+[i for c in n.get('children',[]) for i in textids(c)]
    for item in out['locals']:
        gid=item['group_id'];bindings,_=bind_tree(item['root'],evidence.get(gid,[]))
        def walk(parent):
            kids=parent.get('children',[]);pid=parent['id'];style=parent.get('style',{})
            eligible=(axis(parent)=='row' and len(kids)>1 and pid in geo and all(
                c.get('children') and c['kind'] in ('row','column','button') and c['id'] in geo and c['id'] in bindings
                and not any(c.get('style',{}).get(k,0) for k in ('flex','flexGrow','flexShrink','marginLeft','marginRight'))
                and 'flexBasis' not in c.get('style',{})
                and not isinstance(c.get('style',{}).get('width'),str) for c in kids))
            if eligible:
                bounds=[bindings[c['id']] for c in kids];ids=[i for b in bounds for i in b['source_ocr_ids']]
                eligible=len(ids)==len(set(ids)) and direction([b['source_box'] for b in bounds])=='row'
            if eligible:
                actual=[]
                for child in kids:
                    ids=textids(child)
                    if not ids or any(not fragments.get(i) for i in ids):break
                    actual.append(union([b for i in ids for b in fragments[i]]))
                if len(actual)==len(kids):
                    widths=[geo[c['id']][2]-geo[c['id']][0] for c in kids]
                    desired=[geo[c['id']][0]+(b['source_box'][0]+b['source_box'][2]-a[0]-a[2])/2 for c,b,a in zip(kids,bounds,actual)]
                    border=style.get('borderWidth',0);row=geo[pid]
                    left=max(row[0]+border,boxes[gid][0]);right=min(row[2]-border,boxes[gid][2])
                    positions=project_lefts(desired,widths,left,right)
                    errors=[]
                    if positions is not None:
                        for c,b,a,x in zip(kids,bounds,actual,positions):
                            dx=x-geo[c['id']][0];source=b['source_box'];translated=[a[0]+dx,a[2]+dx]
                            errors.append({'node':c['id'],'source':source,'translated_text_x':translated,
                                'center_error_x':abs(sum(translated)-source[0]-source[2])/2,
                                'edge_error_x':max(abs(translated[0]-source[0]),abs(translated[1]-source[2]))})
                    if positions is None or any(e['center_error_x']>8 or e['edge_error_x']>12 for e in errors):
                        skips.append({'group':gid,'node':pid,'reason':'fixed footprints cannot satisfy bounds and unchanged source-position thresholds','widths':widths,'source_desired_lefts':desired,'errors':errors})
                    elif max(abs(x-geo[c['id']][0]) for x,c in zip(positions,kids))>1/64:
                        def set_style(n,key,value):
                            s=n.setdefault('style',{});before=s.get(key)
                            if before!=value:
                                changes.append({'group':gid,'node':n['id'],'field':key,'before_present':key in s,'before':before,'after':value})
                                s[key]=value
                        set_style(parent,'paddingLeft',positions[0]-row[0]-border)
                        set_style(parent,'paddingRight',row[2]-border-positions[-1]-widths[-1])
                        set_style(parent,'justifyContent','flex-start');set_style(parent,'gap',0)
                        for i,child in enumerate(kids):
                            if i:set_style(child,'marginLeft',positions[i]-positions[i-1]-widths[i-1])
                        solutions.append({'group':gid,'node':pid,'source_support':bounds,'child_widths':widths,
                            'source_desired_lefts':desired,'projected_lefts':positions,'horizontal_source_errors':errors,
                            'objective':'least squared source-center displacement under nonoverlap and ownership',
                            'vertical_positions_and_final_anchors_require_render':True})
                        return  # Do not also move nested descendants in this pass.
            for child in kids:walk(child)
        walk(item['root'])
    restored=deepcopy(out)
    def undo(n):
        for c in reversed(changes):
            if c['node']==n['id']:
                if c['before_present']:n['style'][c['field']]=c['before']
                else:n['style'].pop(c['field'])
        for child in n.get('children',[]):undo(child)
    for g in restored['locals']:undo(g['root'])
    assert restored==local,'NON_GUTTER_MUTATION'
    return out,{'changes':changes,'solutions':solutions,'skips':skips,'new_api_calls':0,
        'content_leaf_styles_fonts_actions_order_unchanged':True,'source_boxes_and_thresholds_unchanged':True,
        'strict_geometry_and_full_xy_anchor_validation_pending':True,'no_score_selection':True}
