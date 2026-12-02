"""Source-bound width allocation for rows of direct label stacks.

Mixed row/column buttons are supported; labels, fonts, actions and decoration
sizes remain exact. Measured line-span sums only propose a width; a fresh render
and unchanged source/geometry gates must verify it. No score selection.
"""
from copy import deepcopy
import math
from .source_token_evidence_v1 import observe
from .source_context_binding_v1 import bind_tree
from .source_layout import direction,union
from .layout_capacity_v2 import line_count
from .source_row_tracks_v2 import project_lefts
from .feedback_v5 import protected


def repair(local,entry,rendered):
    evidence,source_proof=observe(entry)
    out,proof=allocate(local,entry,rendered,evidence)
    proof['source_token_evidence']=source_proof
    return out,proof


def allocate(local,entry,rendered,evidence):
    out=deepcopy(local);diag=rendered['diagnostics'];geo={};fragments={}
    for n in diag['dslGeometry']:geo.setdefault(n['id'],[]).append(n['box'])
    for f in diag['dslTextFragments']:fragments.setdefault(f['id'],[]).extend(f['lineBoxes'])
    boxes={g['id']:g['box'] for g in entry['preflight']['groups']};changes=[];solutions=[];skips=[]
    def box(ident):return geo[ident][0] if len(geo.get(ident,[]))==1 else None
    def axis(n):return n.get('layout') if n['kind']=='button' else n['kind']
    def number(v):return type(v) in (int,float) and math.isfinite(v)
    for group in out['locals']:
        gid=group['group_id'];root=group['root'];binding,_=bind_tree(root,evidence.get(gid,[]))
        source={e['source_ocr_id']:e for e in evidence.get(gid,[])}
        def propose(parent):
            kids=parent.get('children',[]);ps=parent.get('style',{});pb=box(parent['id'])
            if axis(parent)!='row' or len(kids)<2 or pb is None:return None
            tracks=[];used=[];has_wrap=False
            for child in kids:
                cs=child.get('style',{});cb=box(child['id']);nodes=child.get('children',[])
                labels=[n for n in nodes if n['kind']=='text']
                if (axis(child) not in ('row','column') or cb is None or not labels
                    or any(n['kind'] not in ('text','separator','icon') or n.get('children') for n in nodes)
                    or (axis(child)=='row' and len(nodes)!=1)
                    or not number(cs.get('width')) or cs['width']<=0
                    or any(k in cs for k in ('flex','flexGrow','flexShrink','flexBasis','minWidth','maxWidth'))):return None
                measures=[];width=cs['width']
                for label in labels:
                    ts=label.get('style',{});support=binding.get(label['id']);lines=fragments.get(label['id'],[])
                    if (not support or not lines or box(label['id']) is None or '\n' in label['text'] or '\r' in label['text']
                        or any(k in ts for k in ('width','minWidth','maxWidth','flex','flexGrow','flexShrink','flexBasis','alignSelf'))):return None
                    sb=[source[i]['canonical_box'] for i in support['source_ocr_ids']]
                    if line_count(sb)!=1:return None
                    used.extend(support['source_ocr_ids']);source_box=union(sb);count=line_count(lines)
                    if count is None:return None
                    has_wrap|=count>1
                    ink=sum(b[2]-b[0] for b in lines)
                    left=cs.get('paddingLeft',0)+cs.get('borderWidth',0)+ts.get('marginLeft',0)+ts.get('paddingLeft',0)+ts.get('borderWidth',0)
                    right=cs.get('paddingRight',0)+cs.get('borderWidth',0)+ts.get('marginRight',0)+ts.get('paddingRight',0)+ts.get('borderWidth',0)
                    if count>1:width=max(width,math.ceil((ink+left+right+1)*64)/64)
                    centered=(axis(child)=='column' and cs.get('alignItems')=='center') or (axis(child)=='row' and cs.get('justifyContent')=='center')
                    if ts.get('textAlign') not in (None,'left','center'):return None
                    if ts.get('textAlign')=='center':centered=True
                    measures.append({'label':label['id'],'ink_width_estimate':ink,'left_inset':left,'right_inset':right,
                        'centered':centered,'source':source_box,'source_support':support,'old_lines':count})
                if any(box(n['id']) is None or box(n['id'])[2]-box(n['id'])[0]>width-cs.get('paddingLeft',0)-cs.get('paddingRight',0)-2*cs.get('borderWidth',0) for n in nodes if n['kind']!='text'):return None
                for m in measures:
                    m['ink_offset']=m['left_inset']+(width-m['left_inset']-m['right_inset']-m['ink_width_estimate'])/2 if m['centered'] else m['left_inset']
                    m['desired_left']=(m['source'][0]+m['source'][2]-m['ink_width_estimate'])/2-m['ink_offset']
                wanted=sum(m['desired_left'] for m in measures)/len(measures)
                tracks.append({'child':child,'width':width,'labels':measures,'desired_left':wanted,
                               'source':union([m['source'] for m in measures])})
            if not has_wrap:return None
            if len(set(used))!=len(used) or direction([t['source'] for t in tracks])!='row':return None
            border=ps.get('borderWidth',0);region=boxes[gid]
            left=max(pb[0]+border,region[0],0);right=min(pb[2]-border,region[2],entry['preflight']['canvas'][0])
            widths=[t['width'] for t in tracks];positions=project_lefts([t['desired_left'] for t in tracks],widths,left,right)
            if positions is None:
                skips.append({'group':gid,'node':parent['id'],'reason':'required label tracks exceed available source-owned row','widths':widths,'available':right-left});return None
            for t,x in zip(tracks,positions):
                for m in t['labels']:
                    a=x+m['ink_offset'];b=a+m['ink_width_estimate'];source_box=m['source']
                    if abs((a+b-source_box[0]-source_box[2])/2)>8 or max(abs(a-source_box[0]),abs(b-source_box[2]))>12:
                        skips.append({'group':gid,'node':parent['id'],'reason':'stack label spans cannot jointly satisfy unchanged source x thresholds'});return None
            return tracks,positions,pb,border
        def put(node,key,value):
            style=node.setdefault('style',{});old=style.get(key)
            if old!=value:
                changes.append({'group':gid,'node':node['id'],'field':key,'before_present':key in style,'before':old,'after':value})
                style[key]=value
        def walk(parent):
            result=propose(parent)
            if result:
                tracks,positions,pb,border=result
                put(parent,'paddingLeft',positions[0]-pb[0]-border)
                put(parent,'paddingRight',pb[2]-border-positions[-1]-tracks[-1]['width'])
                put(parent,'justifyContent','flex-start');put(parent,'gap',0)
                for i,t in enumerate(tracks):
                    put(t['child'],'width',t['width'])
                    if 'marginRight' in t['child']['style']:put(t['child'],'marginRight',0)
                    if i==0 and 'marginLeft' in t['child']['style']:put(t['child'],'marginLeft',0)
                    if i:put(t['child'],'marginLeft',max(0,positions[i]-positions[i-1]-tracks[i-1]['width']))
                solutions.append({'group':gid,'node':parent['id'],'tracks':[{k:deepcopy(v) for k,v in t.items() if k!='child'} for t in tracks],
                                  'lefts':positions,'requires_fresh_render':True})
                return
            for child in parent.get('children',[]):walk(child)
        walk(root)
    assert protected(out)==protected(local),'LEAF_STYLE_CONTENT_OR_TREE_MUTATION'
    restored=deepcopy(out);nodes={}
    def visit(n):
        nodes[n['id']]=n
        for c in n.get('children',[]):visit(c)
    for g in restored['locals']:visit(g['root'])
    for change in reversed(changes):
        s=nodes[change['node']]['style']
        if change['before_present']:s[change['field']]=change['before']
        else:s.pop(change['field'])
    assert restored==local,'UNRECORDED_MUTATION'
    return out,{'changes':changes,'solutions':solutions,'skips':skips,'exact_undo':True,
                'protected_leaf_styles_content_actions_order':True,'new_api_calls':0,
                'source_bounds_and_acceptance_thresholds_unchanged':True,
                'scope':'rows of uniquely source-bound direct-label stacks; mixed row/column buttons supported',
                'limits':'line-span sum is a width proposal, not a shaping oracle. Fresh render, full geometry, source xy positions and metrics required.'}
