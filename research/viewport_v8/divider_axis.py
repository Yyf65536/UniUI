"""Resolve a provably impossible row of two explicitly full-width branches.

Only root orientation changes. This does not promise source divider position
or repair typography; all children, styles, sizes and actions remain exact.
"""
from copy import deepcopy


def repair(shallow,local,entry):
    sh=deepcopy(shallow);out=deepcopy(local);changes=[]
    boxes={g['id']:g['box'] for g in entry['preflight']['groups']}
    plans={g['id']:g for g in sh['groups']}
    for item in out['locals']:
        root=item['root'];children=root.get('children',[]);gid=item['group_id'];b=boxes[gid]
        if root['kind']!='row' or len(children)!=2:continue
        content,divider=children;ds=divider.get('style',{});cs=content.get('style',{});rs=root.get('style',{})
        if content['kind'] not in ('row','column') or divider['kind']!='separator':continue
        if type(ds.get('height')) not in (int,float) or not 0<ds['height']<=2:continue
        if not ds.get('backgroundColor') or type(cs.get('height')) not in (int,float):continue
        width=b[2]-b[0]-rs.get('paddingLeft',0)-rs.get('paddingRight',0)-2*rs.get('borderWidth',0)
        full=lambda value:value=='100%' or type(value) in (int,float) and abs(value-width)<.001
        if not full(cs.get('width')) or not full(ds.get('width')):continue
        if any(s.get(k,0) for s in (cs,ds) for k in ('marginLeft','marginRight')):continue
        h=sum(s['height']+s.get('marginTop',0)+s.get('marginBottom',0) for s in (cs,ds))
        h+=rs.get('paddingTop',0)+rs.get('paddingBottom',0)+rs.get('gap',0)+2*rs.get('borderWidth',0)
        if h>b[3]-b[1]+1:continue
        root['kind']='column';plans[gid]['layout']='column'
        changes.append({'group':gid,'node':root['id'],'before':'row','after':'column',
            'two_full_width_children':width,'required_column_height':h,'source_available_height':b[3]-b[1],
            'reason':'full-width content plus full-width horizontal divider cannot coexist side by side; vertical dimensions fit without resizing'})
    restored=deepcopy(out);restored_sh=deepcopy(sh)
    for c in changes:
        next(x for x in restored['locals'] if x['group_id']==c['group'])['root']['kind']=c['before']
        next(x for x in restored_sh['groups'] if x['id']==c['group'])['layout']=c['before']
    assert restored==local and restored_sh==shallow
    return sh,out,{'changes':changes,'all_styles_sizes_content_actions_unchanged':True,
        'no_geometry_tolerance_change':True,'source_position_review_still_required':True}
