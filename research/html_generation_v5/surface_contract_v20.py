"""Prospective shared V20 surface and text-line-box contract.

Ordinary per-side borders/radii map directly to HTML and RN. Text lineHeight is
positive and may be smaller than fontSize; input/icon restrictions are retained.
No generated style is clamped, removed or inferred. Earlier files stay frozen.
"""
from copy import deepcopy
import math,re,sys
from viewport_v2 import dsl as legacy
from viewport_v2.dsl import need,NUMERIC,COLORS,ENUMS,KINDS,ICONS
from viewport_v3.contracts import check_shallow,schema_errors,local_schema,KIND_FIELDS
from viewport_v3.errors import issue,pointer
from viewport_v4.contracts import check_local as ORIGINAL_CHECK
ORIGINAL_VALIDATE=legacy.validate_node
NUMERIC_ADDITIONS={'borderTopWidth','borderRightWidth','borderLeftWidth',
 'borderTopLeftRadius','borderTopRightRadius','borderBottomLeftRadius','borderBottomRightRadius'}
COLOR_ADDITIONS={'borderTopColor','borderRightColor','borderLeftColor'}
_enabled=False


def enable():
    global _enabled
    NUMERIC.update(NUMERIC_ADDITIONS);COLORS.update(COLOR_ADDITIONS)
    if _enabled:return
    for name,module in list(sys.modules.items()):
        if module is None or name==__name__ or not name.startswith(('viewport_','paper_','html_generation_v5')):continue
        if getattr(module,'validate_node',None) is ORIGINAL_VALIDATE:module.validate_node=validate_node
        if getattr(module,'check_local',None) is ORIGINAL_CHECK:module.check_local=check_local
    _enabled=True


def validate_node(node,ids=None,depth=0):
    ids=set() if ids is None else ids
    need(depth<=10 and isinstance(node,dict),'NODE_DEPTH')
    need(set(node)<= {'id','kind','role','style','children','text','icon','placeholder','value','action','disabled','checked','keyboardType','secureTextEntry','layout','placeholderColor'},'NODE_FIELDS')
    ident=node.get('id');kind=node.get('kind')
    need(isinstance(ident,str) and re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,63}',ident) and ident not in ids,'NODE_ID');ids.add(ident)
    need(len(ids)<=250 and kind in KINDS,'NODE_KIND_OR_COUNT')
    need(isinstance(node.get('role'),str) and node['role'].strip(),'NODE_ROLE')
    style=node.get('style',{});need(isinstance(style,dict),'NODE_STYLE')
    for k,v in style.items():
        need(k in NUMERIC|COLORS|set(ENUMS),'STYLE_UNSUPPORTED:'+k)
        if k in {'width','minWidth','maxWidth'} and isinstance(v,str):
            need(re.fullmatch(r'(?:100|[0-9]{1,2})(?:\.[0-9]+)?%',v) is not None and 0<float(v[:-1])<=100,'STYLE_PERCENT:'+k)
        elif k in NUMERIC:
            need(type(v) in (int,float) and math.isfinite(v) and v>=0,'STYLE_NUMERIC:'+k)
            if k in {'width','height','fontSize','lineHeight'}:need(v>0,'STYLE_POSITIVE:'+k)
        elif k in COLORS:need(isinstance(v,str) and re.fullmatch(r'#[0-9a-fA-F]{6}',v),'STYLE_COLOR:'+k)
        else:need(v in ENUMS[k],'STYLE_ENUM:'+k)
    allowed={'text':{'text'},'button':{'action','disabled','layout'},'input':{'placeholder','value','placeholderColor','disabled','keyboardType','secureTextEntry'},'icon':{'icon'},'checkbox':{'action','disabled','checked'}}
    need(set(node)-{'id','kind','role','style','children'} <= allowed.get(kind,set()),'KIND_SPECIFIC_FIELDS')
    children=node.get('children',[]);need(isinstance(children,list),'CHILDREN')
    if kind in ('row','column','button'):
        need(children and 'text' not in node,'CONTAINER_CHILDREN')
    else:need(not children,'LEAF_CHILDREN')
    if kind=='text':need(isinstance(node.get('text'),str) and node['text'],'TEXT')
    if kind in ('text','input'):
        need(all(k in style for k in ('fontSize','lineHeight','color')),'TYPOGRAPHY_REQUIRED')
        if kind=='input':need(style['lineHeight']>=style['fontSize'],'LINE_HEIGHT')
    if kind=='button':need(node.get('layout') in ('row','column'),'BUTTON_LAYOUT_REQUIRED')
    if 'placeholderColor' in node:need(kind=='input' and isinstance(node['placeholderColor'],str) and re.fullmatch(r'#[0-9a-fA-F]{6}',node['placeholderColor']),'PLACEHOLDER_COLOR')
    if kind=='input':
        need(isinstance(node.get('placeholder',''),str) and isinstance(node.get('value',''),str),'INPUT_TEXT')
        need(node.get('keyboardType','default') in {'default','phone-pad','numeric','email-address'},'KEYBOARD')
    if kind=='icon':need(node.get('icon') in ICONS,'ICON')
    for k in ('disabled','checked','secureTextEntry'):
        if k in node:need(type(node[k]) is bool,'BOOLEAN:'+k)
    if 'action' in node:need(isinstance(node['action'],str) and re.fullmatch(r'[A-Za-z][A-Za-z0-9_.-]{0,60}',node['action']),'ACTION_ID')
    for child in children:validate_node(child,ids,depth+1)
    return ids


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
                if kind=='input' and type(fs) in (int,float) and type(lh) in (int,float) and lh<fs:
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

