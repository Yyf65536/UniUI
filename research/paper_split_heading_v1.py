"""Separate a source-spanning heading from two independently measured body tracks."""
from copy import deepcopy
import math

from paper_source_column_fit_v1 import source_rows, rendered_text
from viewport_v8.source_layout import bind_tree, union


def first_glyph(node, fragments):
    boxes = fragments[node['id']]
    top=min(b[1] for b in boxes)
    return union([b for b in boxes if abs(b[1]-top)<1])


def repair(local, entry, diagnostics):
    evidence=source_rows(entry)
    boxes={row['id']:row['box'] for row in diagnostics['dslGeometry']}
    fragments={}
    for row in diagnostics['dslTextFragments']:
        fragments.setdefault(row['id'],[]).extend(row['lineBoxes'])
    revised=deepcopy(local)
    changes=[]
    for item in revised['locals']:
        root=item['root']; kids=root.get('children',[])
        if root['kind']!='row' or len(kids)!=2 or any(c['kind']!='column' or
           len(c.get('children',[]))!=2 or c['children'][0]['kind']!='text' or
           c['children'][1]['kind']!='column' for c in kids):
            continue
        headings=[c['children'][0] for c in kids]
        bodies=[c['children'][1] for c in kids]
        if any(h['id'] not in fragments for h in headings):
            continue
        binding,_=bind_tree(root,evidence[item['group_id']])
        if any(h['id'] not in binding for h in headings):
            continue
        hsource=[binding[h['id']]['source_box'] for h in headings]
        candidates=[[n for n in b['children'] if n['kind']=='text' and n['id'] in binding
                     and n['id'] in fragments] for b in bodies]
        if any(len(c)<2 for c in candidates):
            continue
        source_x=[min(binding[n['id']]['source_box'][0] for n in c) for c in candidates]
        if not (hsource[0][2]<hsource[1][0]<source_x[1] and
                hsource[1][2]>source_x[1] and
                all(binding[n['id']]['source_box'][1]>max(s[3] for s in hsource)
                    for c in candidates for n in c)):
            continue
        # The right heading starts to the left of its own body track. Giving it
        # an independent row avoids squeezing the metadata or shifting the title.
        title_box=first_glyph(headings[1],fragments)
        if title_box[0]-hsource[1][0]<24:
            continue
        frame=boxes[root['id']]
        hx,hy,hw,hh=[],[],[],[]
        for n,s in zip(headings,hsource):
            box=boxes[n['id']]
            actual=union(rendered_text(n,fragments))
            style=n['style']
            if any(style.get(k,0) for k in ('width','height','marginLeft','marginTop','marginBottom','marginRight')):
                break
            pad_left=style.get('paddingLeft',style.get('padding',0))
            pad_right=style.get('paddingRight',style.get('padding',0))
            hx.append(s[0]-pad_left)
            hy.append(box[1]+(s[1]+s[3]-actual[1]-actual[3])/2)
            hw.append(math.ceil(actual[2]-actual[0]+pad_left+pad_right+1))
            hh.append(box[3]-box[1])
        if len(hx)!=2 or hx[0]+hw[0]>hx[1] or hx[0]<frame[0] or hy[0]<frame[1] or hy[1]<frame[1]:
            continue
        widths=[math.ceil(max(binding[n['id']]['source_box'][2]-source_x[0] for n in candidates[0])+4),
                boxes[bodies[1]['id']][2]-boxes[bodies[1]['id']][0]]
        if source_x[0]+widths[0]>source_x[1] or source_x[1]+widths[1]>frame[2]:
            continue
        body_y=[]
        for b,known in zip(bodies,candidates):
            n=known[0];nbox=boxes[n['id']];box=boxes[b['id']]
            actual=union(rendered_text(n,fragments)); src=binding[n['id']]['source_box']
            old_padding=b['style'].get('paddingTop',0)
            body_y.append(box[1]+old_padding+(src[1]+src[3]-actual[1]-actual[3])/2)
        header_top=min(hy);header_end=max(y+h for y,h in zip(hy,hh));body_top=min(body_y)
        if body_top<header_end:
            continue
        # Refuse the change when the observed body heights cannot fit below the heading.
        if any(y+(boxes[b['id']][3]-boxes[b['id']][1])-b['style'].get('paddingTop',0)>frame[3]+1
               for y,b in zip(body_y,bodies)):
            continue
        prefix=root['id']+'_split'
        def container(suffix, kind, style, children):
            return dict(id=prefix+suffix,kind=kind,role={'_outer':'separate heading and content',
               '_header':'spanning heading row','_body':'parallel body tracks',
               '_lead':'heading badge track','_title':'heading title track'}[suffix],
                        style=style,children=children)
        header=container('_header','row',
          dict(paddingLeft=hx[0]-frame[0],marginTop=header_top-frame[1],alignItems='flex-start',gap=hx[1]-hx[0]-hw[0]),
          [container('_lead','column',dict(width=hw[0],marginTop=hy[0]-header_top),[headings[0]]),
           container('_title','column',dict(width=hw[1],marginTop=hy[1]-header_top),[headings[1]])])
        for i,b in enumerate(bodies):
            b['style'].update(width=widths[i],paddingTop=0,marginTop=body_y[i]-body_top)
        body=container('_body','row',
          dict(marginTop=body_top-header_end,paddingLeft=source_x[0]-frame[0],
               alignItems='flex-start',gap=source_x[1]-source_x[0]-widths[0]),bodies)
        for k in ('padding','paddingLeft','paddingRight','paddingTop','paddingBottom','gap'):
            root['style'].pop(k,None)
        root['children']=[container('_outer','column',dict(width='100%'),[header,body])]
        changes.append(dict(group=item['group_id'],headings=[n['id'] for n in headings],
                            source_headings=hsource,body_left=source_x,body_width=widths))
    return revised,changes
