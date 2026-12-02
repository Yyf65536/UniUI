"""Recognize horizontal spacing as a cause of single-line text wrapping.

One analytic parent-spacing reduction. Never change leaf sizes, typography,
contents, sibling order, region size or canonical validation thresholds.
"""
from copy import deepcopy
from .source_layout import bind_tree
from viewport_v4.live import ocr_evidence


def repair(local,entry,rendered,gate):
    out=deepcopy(local);diag=rendered['diagnostics'];geo={x['id']:x['box'] for x in diag['dslGeometry']}
    fragments={}
    for f in diag['dslTextFragments']:fragments.setdefault(f['id'],[]).extend(f['lineBoxes'])
    evidence=ocr_evidence(entry);changes=[];skips=[]
    bad={i.get('node') for i in gate['issues'] if i.get('code') in ('NODE_OUTSIDE_OWNERSHIP','GLYPH_OUTSIDE_OWNERSHIP')}
    for group in out['locals']:
        gid=group['group_id'];bindings,_=bind_tree(group['root'],evidence.get(gid,[]))
        def walk(parent):
            kids=parent.get('children',[]);style=parent.get('style',{})
            axis=parent.get('layout') if parent['kind']=='button' else parent['kind']
            if axis=='row' and len(kids)>1 and parent['id'] in geo and all(not c.get('children') and c['id'] in geo for c in kids):
                wrapped=[c for c in kids if c['kind']=='text' and c['id'] in bad and len(fragments.get(c['id'],[]))>1]
                if wrapped:
                    source_single=all(c['id'] in bindings and
                        bindings[c['id']]['source_box'][3]-bindings[c['id']]['source_box'][1]<=1.5*c['style']['lineHeight']
                        and not any(k in c['style'] for k in ('width','maxWidth','minWidth','flex')) for c in wrapped)
                    if source_single:
                        intrinsic=0
                        for c in kids:
                            s=c['style'];box=geo[c['id']]
                            if c in wrapped:
                                width=sum(b[2]-b[0] for b in fragments[c['id']])+s.get('paddingLeft',0)+s.get('paddingRight',0)+2*s.get('borderWidth',0)+1
                            else:width=box[2]-box[0]
                            intrinsic+=width+s.get('marginLeft',0)+s.get('marginRight',0)
                        b=geo[parent['id']];available=b[2]-b[0]-2*style.get('borderWidth',0)
                        keys=['paddingLeft','paddingRight','gap']
                        blank=style.get('paddingLeft',0)+style.get('paddingRight',0)+style.get('gap',0)*(len(kids)-1)
                        if intrinsic>available or blank<=0:
                            skips.append({'group':gid,'node':parent['id'],'reason':'immutable glyphs/footprints cannot fit by changing available parent spacing',
                                'intrinsic_width_with_rounding_margin':intrinsic,'available_width':available,'parent_blank_width':blank})
                        elif intrinsic+blank>available:
                            factor=max(0,(available-intrinsic)/blank)
                            for key in keys:
                                value=style.get(key)
                                if type(value) in (int,float) and value>0:
                                    after=value*factor;style[key]=after
                                    changes.append({'group':gid,'node':parent['id'],'field':key,'before':value,'after':after,
                                        'intrinsic_width_with_rounding_margin':intrinsic,'available_width':available,
                                        'source_bound_wrapped_text_ids':[c['id'] for c in wrapped],
                                        'reason':'source single-line text wraps from horizontal blank space; vertical symptom does not justify font shrink'})
            for child in kids:walk(child)
        walk(group['root'])
    restored=deepcopy(out)
    def undo(node):
        for c in changes:
            if c['node']==node['id']:node['style'][c['field']]=c['before']
        for child in node.get('children',[]):undo(child)
    for group in restored['locals']:undo(group['root'])
    assert restored==local
    return out,{'changes':changes,'infeasible_spacing_only':skips,
        'all_leaf_styles_text_actions_artwork_hierarchy_unchanged':True,
        'geometry_tolerance_unchanged':True,'selection':'one measured/source-supported spacing solution; no score search'}
