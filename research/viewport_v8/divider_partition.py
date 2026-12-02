"""Separate a trailing full-width divider from its preceding horizontal content.

New semantic row wrapper only; original node styles, content and actions exact.
No typography changes, source-box changes, dropped nodes or clipping.
"""
from copy import deepcopy


def repair(shallow, local, entry):
    sh=deepcopy(shallow);out=deepcopy(local);changes=[]
    boxes={g['id']:g['box'] for g in entry['preflight']['groups']}
    def full(v,w):return v=='100%' or type(v) in (int,float) and abs(v-w)<.001
    def tail_height(node,width):
        style=node.get('style',{})
        if any(style.get(k,0) for k in ('padding','paddingLeft','paddingRight','paddingTop','paddingBottom',
            'marginLeft','marginRight','marginTop','marginBottom','gap','borderWidth')):return None
        if not full(style.get('width'),width):return None
        if node['kind']=='separator':
            h=style.get('height')
            return h if type(h) in (int,float) and 0<h<=2 and style.get('backgroundColor') else None
        if node['kind'] in ('row','column') and len(node.get('children',[]))==1 and 'height' not in style and 'flex' not in style:
            return tail_height(node['children'][0],width)
        return None
    def flatten(node):
        x={k:deepcopy(v) for k,v in node.items() if k!='children'}
        return [x]+[item for c in node.get('children',[]) for item in flatten(c)]
    for item in out['locals']:
        root=item['root'];children=root.get('children',[]);gid=item['group_id'];b=boxes[gid];rs=root['style']
        if root['kind']!='row' or len(children)<3:continue
        width=b[2]-b[0]-rs.get('paddingLeft',rs.get('padding',0))-rs.get('paddingRight',rs.get('padding',0))-2*rs.get('borderWidth',0)
        h=tail_height(children[-1],width)
        if h is None or width<=0:continue
        remaining=b[3]-b[1]-h-rs.get('gap',0)-rs.get('paddingTop',rs.get('padding',0))-rs.get('paddingBottom',rs.get('padding',0))-2*rs.get('borderWidth',0)
        if remaining<=0:continue
        ident=gid+'__source_header_content'
        original=flatten(root)
        if any(n['id']==ident for n in original):continue
        body={'id':ident,'kind':'row','role':'horizontal content before trailing full-width divider',
            'style':{'width':'100%','flex':1,'alignItems':rs.get('alignItems','stretch'),
                     'justifyContent':rs.get('justifyContent','flex-start'),'gap':rs.get('gap',0)},
            'children':children[:-1]}
        root['kind']='column';root['children']=[body,children[-1]]
        next(g for g in sh['groups'] if g['id']==gid)['layout']='column'
        after=[n for n in flatten(root) if n['id']!=ident];after[0]['kind']='row'
        assert after==original,'ORIGINAL_NODES_CHANGED'
        changes.append({'group':gid,'added_container':ident,'source_inner_width':width,
            'available_body_height':remaining,'divider_height':h,'before':'row','after':'column',
            'original_nodes_styles_text_actions_unchanged':True,
            'reason':'full-width trailing separator branch occupies a separate row; preceding content stays horizontal'})
    return sh,out,{'changes':changes,'new_api_calls':0,'source_boxes_and_tolerance_unchanged':True,
                  'geometry_and_source_position_still_require_measurement':True}
