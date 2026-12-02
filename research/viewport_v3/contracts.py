"""One schema for prompts and validation; unchanged v2 semantic constraints.

Only recognized shallow INPUT metadata may be stripped, with an explicit receipt.
No style, node, hierarchy or missing-content repairs are performed here.
"""
from copy import deepcopy
import json
import math
from jsonschema import Draft202012Validator
from viewport_v2 import dsl as legacy
from .errors import issue, pointer

META_FIELDS = {'box', 'core_box', 'native_box', 'native_core_box',
               'name', 'description', 'region_rule'}
RESERVED = {'View','Text','TextInput','Pressable','MaterialIcons','LinearGradient',
            'GeneratedScreen','Props','Platform','React'}
KIND_FIELDS={'text':{'text'},'button':{'action','disabled','layout'},
             'input':{'placeholder','value','placeholderColor','disabled','keyboardType','secureTextEntry'},
             'icon':{'icon'},'checkbox':{'action','disabled','checked'}}


def obj(properties, required):
    return {'type':'object', 'properties':properties, 'required':required,
            'additionalProperties':False}


HEX = {'type':'string', 'pattern':r'^#[0-9a-fA-F]{6}$'}
ROLE = {'type':'string', 'pattern':r'\S'}
BACKGROUND = obj({'color': HEX, 'gradient':obj({
    'colors':{'type':'array','minItems':2,'maxItems':6,'items':HEX},
    'locations':{'type':'array','minItems':2,'maxItems':6,
                 'items':{'type':'number','minimum':0,'maximum':1}}},
    ['colors','locations'])}, ['color'])


def shallow_schema(group_ids):
    group = obj({'id':{'type':'string','enum':list(group_ids)},
                 'component':{'type':'string','pattern':r'^[A-Z][A-Za-z0-9]{2,45}$'},
                 'role':ROLE,'layout':{'enum':['row','column']}},
                ['id','component','role','layout'])
    return obj({'schema':{'const':'uniui-shallow-v2'}, 'background':BACKGROUND,
                'groups':{'type':'array','minItems':len(group_ids),
                          'maxItems':len(group_ids),'items':group}},
               ['schema','background','groups'])


def local_schema(group_ids):
    styles = {}
    for key in sorted(legacy.NUMERIC):
        numeric = {'type':'number', 'minimum':0}
        if key in {'width','height','fontSize','lineHeight'}:
            numeric = {'type':'number','exclusiveMinimum':0}
        if key in {'width','minWidth','maxWidth'}:
            numeric = {'anyOf':[numeric, {'type':'string',
                'pattern':r'^(?:100|[0-9]{1,2})(?:\.[0-9]+)?%$'}]}
        styles[key] = numeric
    styles.update({key:HEX for key in sorted(legacy.COLORS)})
    styles.update({key:{'enum':sorted(values)} for key,values in legacy.ENUMS.items()})
    props = {'id':{'type':'string','pattern':r'^[A-Za-z][A-Za-z0-9_-]{0,63}$'},
             'kind':{'enum':sorted(legacy.KINDS)},'role':ROLE,
             'style':obj(styles, []),
             'children':{'type':'array','items':{'$ref':'#/$defs/node'}},
             'text':{'type':'string','minLength':1},'icon':{'enum':sorted(legacy.ICONS)},
             'placeholder':{'type':'string'},'value':{'type':'string'},
             'placeholderColor':HEX,'action':{'type':'string','pattern':r'^[A-Za-z][A-Za-z0-9_.-]{0,60}$'},
             'disabled':{'type':'boolean'},'checked':{'type':'boolean'},
             'secureTextEntry':{'type':'boolean'},
             'keyboardType':{'enum':['default','phone-pad','numeric','email-address']},
             'layout':{'enum':['row','column']}}
    node = obj(props, ['id','kind','role'])
    node['allOf']=[]
    for kind in sorted(legacy.KINDS):
        specifics=set(props)-{'id','kind','role','style','children'}
        constraints={'properties':{k:False for k in sorted(specifics-KIND_FIELDS.get(kind,set()))}}
        if kind in ('row','column','button'):
            constraints['required']=['children']
            constraints['properties']['children']={'minItems':1}
        else:constraints['properties']['children']={'maxItems':0}
        if kind in ('text','input'):
            constraints.setdefault('required',[]).append('style')
            constraints['properties']['style']={'required':['fontSize','lineHeight','color']}
        required={'text':'text','icon':'icon','button':'layout'}.get(kind)
        if required:constraints.setdefault('required',[]).append(required)
        node['allOf'].append({'if':{'properties':{'kind':{'const':kind}},'required':['kind']},'then':constraints})
    root = obj({'locals':{'type':'array','minItems':len(group_ids),
                'maxItems':len(group_ids),'items':obj({
                    'group_id':{'type':'string','enum':list(group_ids)},
                    'root':{'$ref':'#/$defs/node'}}, ['group_id','root'])}}, ['locals'])
    root['$defs'] = {'node':node}
    return root


def schema_errors(value, schema, stage):
    errors = []
    for e in sorted(Draft202012Validator(schema).iter_errors(value),
                    key=lambda e: (pointer(e.absolute_path), e.message)):
        path = pointer(e.absolute_path)
        code = 'KIND_SPECIFIC_FIELDS' if e.schema is False else 'SCHEMA_' + str(e.validator).upper()
        if e.validator == 'additionalProperties':
            for key in sorted(set(e.instance)-set(e.schema.get('properties', {}))):
                errors.append(issue(stage, 'STYLE_UNSUPPORTED' if path.endswith('/style') else 'UNKNOWN_FIELD',
                                    path+pointer([key]), 'declared schema property', e.instance[key]))
        elif e.validator == 'required':
            for key in e.validator_value:
                if key not in e.instance:
                    candidate = issue(stage, 'REQUIRED_FIELD', path+pointer([key]), 'present', 'missing')
                    if candidate not in errors:
                        errors.append(candidate)
        else:
            errors.append(issue(stage, code, path, e.validator_value, e.instance,
                                message=e.message))
    # JSON Schema numeric comparisons alone do not reject NaN/Infinity in Python objects.
    def finite(v, path):
        if isinstance(v, float) and not math.isfinite(v):
            errors.append(issue(stage, 'NONFINITE', pointer(path), 'finite', repr(v)))
        elif isinstance(v, dict):
            for k,x in v.items(): finite(x,path+[k])
        elif isinstance(v, list):
            for i,x in enumerate(v): finite(x,path+[i])
    finite(value, [])
    return errors


def normalize_shallow(value, groups):
    result = deepcopy(value)
    changes = []
    authoritative = {g['id']:g for g in groups}
    if isinstance(result,dict) and isinstance(result.get('groups'),list):
        for i,g in enumerate(result['groups']):
            if not isinstance(g,dict): continue
            source = authoritative.get(g.get('id'), {}) if isinstance(g.get('id'), str) else {}
            for key in sorted(set(g) & META_FIELDS):
                changes.append({'path':pointer(['groups',i,key]),'operation':'remove_input_metadata',
                                'discarded_value':g.pop(key),'authoritative_value':source.get(key),
                                'policy':'never use model-echoed metadata as geometry or identity'})
    return result, changes


def check_shallow(value, groups, normalize=True):
    result, changes = normalize_shallow(value,groups) if normalize else (deepcopy(value), [])
    errors = schema_errors(result, shallow_schema([g['id'] for g in groups]), 'shallow')
    if isinstance(result,dict) and isinstance(result.get('groups'),list):
        ids, names = set(), set()
        for i,g in enumerate(result['groups']):
            if not isinstance(g,dict): continue
            for key,seen in [('id',ids),('component',names)]:
                val = g.get(key)
                if isinstance(val,str):
                    if val in seen: errors.append(issue('shallow','DUPLICATE_'+key.upper(),pointer(['groups',i,key]),'unique',val))
                    seen.add(val)
            if isinstance(g.get('component'),str) and g['component'] in RESERVED:
                errors.append(issue('shallow','RESERVED_COMPONENT_NAME',pointer(['groups',i,'component']),'non-reserved identifier',g['component']))
        gradient = result.get('background',{}).get('gradient') if isinstance(result.get('background'),dict) else None
        if isinstance(gradient,dict):
            colors, locations = gradient.get('colors'),gradient.get('locations')
            if isinstance(colors,list) and isinstance(locations,list):
                if len(colors)!=len(locations): errors.append(issue('shallow','GRADIENT_COUNT','/background/gradient','matching lengths',[len(colors),len(locations)]))
                if all(type(x) in (int,float) for x in locations) and locations!=sorted(locations):
                    errors.append(issue('shallow','GRADIENT_LOCATION','/background/gradient/locations','sorted',locations))
    # Frozen validator remains the final gate: normalization is not a semantic relaxation.
    if not errors:
        try: legacy.validate_shallow(result,groups)
        except (ValueError,KeyError,TypeError) as exc:
            errors.append(issue('shallow','LEGACY_CONTRACT','', 'v2 semantic contract',str(exc)))
    return {'value':result, 'normalization':changes, 'issues':errors, 'valid':not errors}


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
            legacy.merge(shallow,value,groups,[1,1])
        except (ValueError,KeyError,TypeError) as exc:
            errors.append(issue('merge','LEGACY_CONTRACT','','v2 semantic contract',str(exc)))
    return {'valid':not errors,'value':deepcopy(value),'issues':errors}


def prompt_schema(stage, groups):
    """The same schema is used by local validation and the request prompt."""
    ids=[g['id'] for g in groups]
    schema=shallow_schema(ids) if stage=='shallow' else local_schema(ids)
    rules={'stage':stage,'authority':'input owns geometry; output only declared fields',
           'group_ids':ids,'semantic_rules':{'unique_group_ids':True,'unique_node_ids':True,
            'max_node_depth':10,'max_total_nodes':250,'lineHeight_gte_fontSize':True,
            'local_root_matches_shallow_layout':True,'nonempty_containers':True,
            'component_names_unique':True,'reserved_component_names':sorted(RESERVED),
            'gradient_locations_sorted_and_count_matches_colors':True,
            'width_percent_range':'0 < value <= 100'}}
    return json.dumps({'json_schema':schema,'rules':rules},ensure_ascii=False,sort_keys=True)
