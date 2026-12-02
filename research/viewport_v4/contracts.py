"""Same local semantic gates as v3; source topology validated separately."""
from copy import deepcopy
from viewport_v2 import dsl as legacy
from viewport_v3.contracts import check_shallow,schema_errors,local_schema,KIND_FIELDS
from viewport_v3.errors import issue,pointer

def check_local(value, shallow, groups):
    checked_shallow=check_shallow(shallow,groups,normalize=False)
    if not checked_shallow['valid']:
        return {'valid':False,'value':deepcopy(value),'issues':checked_shallow['issues']}
    errors = schema_errors(value,local_schema([g['id'] for g in groups]),'local')
    ids=set(); count=0
    def walk(node,path,depth):
        nonlocal count
        if not isinstance(node,dict): return
        count+=1
        ident=node.get('id'); kind=node.get('kind'); style=node.get('style',{})
        if isinstance(ident,str):
            if ident in ids:errors.append(issue('local','NODE_ID',pointer(path+['id']),'globally unique',ident))
            ids.add(ident)
        if depth>10:
            errors.append(issue('local','NODE_DEPTH',pointer(path),'depth <= 10',depth));return
        if isinstance(kind,str):
            for key in sorted(set(node)-{'id','kind','role','style','children'}-KIND_FIELDS.get(kind,set())):
                errors.append(issue('local','KIND_SPECIFIC_FIELDS',pointer(path+[key]),'field allowed for '+kind,key))
        children=node.get('children',[])
        if isinstance(children,list):
            if kind in ('row','column','button') and not children:
                errors.append(issue('local','CONTAINER_CHILDREN',pointer(path+['children']),'non-empty',children))
            if kind not in ('row','column','button') and children:
                errors.append(issue('local','LEAF_CHILDREN',pointer(path+['children']),'empty',children))
            for i,c in enumerate(children):walk(c,path+['children',i],depth+1)
        if kind=='button' and node.get('layout') not in ('row','column'):
            errors.append(issue('local','BUTTON_LAYOUT_REQUIRED',pointer(path+['layout']),'row or column',node.get('layout')))
        if kind=='text' and not isinstance(node.get('text'),str):
            errors.append(issue('local','TEXT',pointer(path+['text']),'non-empty string',node.get('text')))
        if kind=='icon' and (not isinstance(node.get('icon'),str) or node['icon'] not in legacy.ICONS):
            errors.append(issue('local','ICON',pointer(path+['icon']),sorted(legacy.ICONS),node.get('icon')))
        if isinstance(style,dict):
            for key,val in style.items():
                if key in {'width','minWidth','maxWidth'} and isinstance(val,str) and val.endswith('%'):
                    try: valid = 0<float(val[:-1])<=100
                    except ValueError: valid=False
                    if not valid:errors.append(issue('local','STYLE_PERCENT',pointer(path+['style',key]),'0 < percent <= 100',val))
            if kind in ('text','input'):
                for key in ('fontSize','lineHeight','color'):
                    if key not in style:errors.append(issue('local','TYPOGRAPHY_REQUIRED',pointer(path+['style',key]),'present','missing'))
                fs,lh=style.get('fontSize'),style.get('lineHeight')
                if type(fs) in (int,float) and type(lh) in (int,float) and lh<fs:
                    errors.append(issue('local','LINE_HEIGHT',pointer(path+['style','lineHeight']),{'minimum_fontSize':fs},lh))
    locals_=value.get('locals') if isinstance(value,dict) else None
    if isinstance(locals_,list):
        seen=set()
        plan={g['id']:g['layout'] for g in shallow['groups']}
        for i,item in enumerate(locals_):
            if not isinstance(item,dict):continue
            gid=item.get('group_id')
            if isinstance(gid,str):
                if gid in seen:errors.append(issue('merge','DUPLICATE_GROUP',pointer(['locals',i,'group_id']),'unique',gid))
                seen.add(gid)
            root=item.get('root')
            if isinstance(root,dict) and isinstance(gid,str) and gid in plan and root.get('kind')!=plan[gid]:
                errors.append(issue('merge','LOCAL_SHALLOW_LAYOUT_MISMATCH',pointer(['locals',i,'root','kind']),plan[gid],root.get('kind'),group_id=gid))
            walk(root,['locals',i,'root'],0)
        missing=set(plan)-seen
        if missing:errors.append(issue('merge','LOCAL_COMPLETE_GROUPS','/locals',sorted(plan),sorted(seen),missing=sorted(missing)))
    if count>250:errors.append(issue('local','NODE_COUNT','/locals','<= 250 nodes',count))
    if not errors:
        try:
            global_ids=set()
            for item in value['locals']:legacy.validate_node(item['root'],global_ids)
        except (ValueError,KeyError,TypeError) as exc:
            errors.append(issue('merge','LEGACY_CONTRACT','','v2 semantic contract',str(exc)))
    return {'valid':not errors,'value':deepcopy(value),'issues':errors}

