"""Source-bound spacing in fixed-height columns, including direct text children.

Only child marginTop and parent gap may change. Typography, all content,
actions, artwork dimensions, source frames and tree order remain identical.
Deepest disjoint columns receive one measured pass; no score-driven retries.
"""
from copy import deepcopy
import math
from viewport_v4.live import ocr_evidence
from .source_context_binding_v1 import bind_tree
from .source_layout import union
from .source_row_tracks_v2 import project_lefts


def repair(local,entry,capture):
    return allocate(local,entry,capture,ocr_evidence(entry))


def allocate(local,entry,capture,evidence):
    out=deepcopy(local);diag=capture['diagnostics'];geo={};fragments={}
    for g in diag['dslGeometry']:geo.setdefault(g['id'],[]).append(g['box'])
    for t in diag['dslTextFragments']:fragments.setdefault(t['id'],[]).extend(t['lineBoxes'])
    frames={g['id']:g['box'] for g in entry['preflight']['groups']}
    changes=[];solutions=[];skips=[]
    def number(v):return type(v) in (float,int) and math.isfinite(v) and v>=0
    def box(ident):return geo[ident][0] if len(geo.get(ident,[]))==1 else None
    def members(n):return [n]+[x for c in n.get('children',[]) for x in members(c)]
    def axis(n):return n.get('layout') if n['kind']=='button' else n['kind']
    for group in out['locals']:
        gid=group['group_id'];binding,_=bind_tree(group['root'],evidence.get(gid,[]));changed=set()
        def attempt(parent):
            kids=parent.get('children',[]);style=parent.get('style',{});pb=box(parent['id'])
            if (axis(parent)!='column' or len(kids)<3 or kids[0]['kind']!='text' or pb is None
                or not number(style.get('height')) or style['height']<=0
                or style.get('justifyContent','flex-start')!='flex-start'
                or style.get('flexWrap','nowrap')!='nowrap' or not number(style.get('gap',0))):return
            descendants=members(parent)
            if any(n['id'] in changed for n in descendants):return
            if any(box(n['id']) is None for n in descendants):return
            for child in kids:
                cs=child.get('style',{})
                if (child['kind'] not in ('text','row','column','button')
                    or not number(cs.get('marginTop',0)) or cs.get('marginBottom',0)
                    or any(k in cs for k in ('flex','flexGrow','flexShrink','flexBasis','minHeight','maxHeight'))
                    or isinstance(cs.get('height'),str)):return
            if any(c['id'] not in binding for c in kids):
                skips.append({'group':gid,'parent':parent['id'],'reason':'missing unique source child binding'});return
            source=[binding[c['id']] for c in kids];source_ids=[i for s in source for i in s['source_ocr_ids']]
            sb=[s['source_box'] for s in source]
            if len(source_ids)!=len(set(source_ids)) or any(a[3]>b[1]+1 for a,b in zip(sb,sb[1:])):
                skips.append({'group':gid,'parent':parent['id'],'reason':'source order ambiguous or overlapping'});return
            texts=[[n for n in members(c) if n['kind']=='text'] for c in kids]
            if any(not ts or any(n['id'] not in binding or not fragments.get(n['id']) for n in ts) for ts in texts):return
            actual=[union([b for t in ts for b in fragments[t['id']]]) for ts in texts]
            border=style.get('borderWidth',0);bottom_pad=style.get('paddingBottom',style.get('padding',0))
            if not number(border) or not number(bottom_pad):return
            header=box(kids[0]['id']);region=frames[gid]
            lower=math.ceil(max(header[3],region[1])*64)/64
            upper=math.floor(min(pb[3]-border-bottom_pad,region[3])*64)/64
            heights=[box(c['id'])[3]-box(c['id'])[1] for c in kids[1:]]
            desired=[box(c['id'])[1]+(s['source_box'][1]+s['source_box'][3]-a[1]-a[3])/2
                for c,s,a in zip(kids[1:],source[1:],actual[1:])]
            projected=project_lefts(desired,heights,lower,upper)
            if projected is None:
                skips.append({'group':gid,'parent':parent['id'],'reason':'unchanged child heights cannot fit',
                    'heights':heights,'bounds_y':[lower,upper]});return
            tops=[round(y*64)/64 for y in projected]
            if tops[0]<lower or tops[-1]+heights[-1]>upper or any(a+h>b for a,h,b in zip(tops,heights,tops[1:])):return
            witnesses=[];movement=[]
            for child,ts,top in zip(kids[1:],texts[1:],tops):
                cb=box(child['id']);dy=top-cb[1]
                movement.append({'node':child['id'],'translation_y':dy,'before_box':cb,
                    'descendant_ids':[n['id'] for n in members(child)]})
                for t in ts:
                    ab=union(fragments[t['id']]);source_box=binding[t['id']]['source_box']
                    after=[ab[1]+dy,ab[3]+dy]
                    witnesses.append({'node':t['id'],'source_box':source_box,'before_box':ab,'translated_y':after,
                        'center_error_y':abs(sum(after)-source_box[1]-source_box[3])/2,
                        'edge_error_y':max(abs(after[0]-source_box[1]),abs(after[1]-source_box[3]))})
                # A bound wrapper cannot hide a child already outside it.
                if any(box(n['id'])[1]+dy<max(pb[1],region[1]) or box(n['id'])[3]+dy>upper for n in members(child)):
                    skips.append({'group':gid,'parent':parent['id'],'reason':'descendant footprint exceeds proposed source bounds'});return
            if any(w['center_error_y']>8 or w['edge_error_y']>12 for w in witnesses):
                skips.append({'group':gid,'parent':parent['id'],'reason':'unchanged source y thresholds cannot be met','witnesses':witnesses});return
            if max(abs(m['translation_y']) for m in movement)<=1/64:return
            start=len(changes)
            def put(node,key,value):
                s=node.setdefault('style',{});before=s.get(key)
                if before!=value:
                    changes.append({'group':gid,'node':node['id'],'field':key,'before_present':key in s,'before':before,'after':value})
                    s[key]=value;changed.add(node['id'])
            if style.get('gap',0):put(parent,'gap',0)
            previous=header[3]
            for child,top,h in zip(kids[1:],tops,heights):
                put(child,'marginTop',top-previous);previous=top+h
            if len(changes)>start:
                solutions.append({'group':gid,'parent':parent['id'],'header_unchanged':kids[0]['id'],
                    'child_moves':movement,'text_y_witnesses':witnesses,'source_support':source,
                    'parent_box_unchanged':pb,'bounds_y':[lower,upper],'actual_rerender_required':True})
        def walk(parent):
            for child in parent.get('children',[]):walk(child)
            attempt(parent)
        walk(group['root'])
    restored=deepcopy(out);nodes={n['id']:n for g in restored['locals'] for n in members(g['root'])}
    for change in reversed(changes):
        s=nodes[change['node']]['style'];assert s[change['field']]==change['after']
        if change['before_present']:s[change['field']]=change['before']
        else:s.pop(change['field'])
    assert restored==local,'NON_SPACING_MUTATION'
    return out,{'changes':changes,'solutions':solutions,'skips':skips,'exact_undo_pass':True,
        'only_marginTop_and_parent_gap':True,'text_fonts_lineHeight_color_actions_artwork_unchanged':True,
        'new_api_calls':0,'source_y_thresholds':{'center':8,'edge':12},
        'whole_page_acceptance':None,'selection':'one deepest-disjoint source-supported projection, no score search'}
