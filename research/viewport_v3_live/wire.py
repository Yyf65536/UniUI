"""Strict Responses schemas lowered losslessly to the unchanged canonical DSL.

Sparse styles are key/value arrays to avoid emitting dozens of null fields per
node. Host owns root layout, group identity and namespaces; model owns semantic
content and child hierarchy. No guessed malformed-JSON or style repairs.
"""
from copy import deepcopy
from jsonschema import Draft202012Validator
from viewport_v2.dsl import NUMERIC, COLORS, ENUMS, ICONS
from viewport_v3.errors import ContractError, issue


def obj(props):
    return {'type':'object','properties':props,'required':list(props),'additionalProperties':False}


def nullable(schema):return {'anyOf':[schema,{'type':'null'}]}
STRING={'type':'string'}
ROLE={'type':'string','minLength':1}
HEX={'type':'string','pattern':'^#[0-9a-fA-F]{6}$'}
ID={'type':'string','pattern':'^[A-Za-z][A-Za-z0-9_-]{0,50}$'}


def style_schema():
    variants=[]
    for key in sorted(NUMERIC|COLORS|set(ENUMS)):
        if key in NUMERIC:
            value={'type':'number','minimum':0}
            if key in {'width','height','fontSize','lineHeight'}:value={'type':'number','exclusiveMinimum':0}
            if key in {'width','minWidth','maxWidth'}:
                value={'anyOf':[value,{'type':'string','pattern':'^(?:100|[0-9]{1,2})(?:\\.[0-9]+)?%$'}]}
        elif key in COLORS:value=HEX
        else:value={'type':'string','enum':sorted(ENUMS[key])}
        variants.append(obj({'key':{'type':'string','enum':[key]},'value':value}))
    return {'type':'array','items':{'anyOf':variants},'maxItems':len(variants)}


def shallow_schema(groups, background=None):
    gradient=obj({'colors':{'type':'array','items':HEX,'minItems':2,'maxItems':6},
                  'locations':{'type':'array','items':{'type':'number','minimum':0,'maximum':1},'minItems':2,'maxItems':6}})
    bg=obj({'color':HEX,'gradient':nullable(gradient)})
    if background is not None:
        bg=obj({'color':{'type':'string','enum':[background['color']]},
                'gradient':{'type':'null'} if 'gradient' not in background else gradient})
    group_props={g['id']:obj({'component':{'type':'string','pattern':'^[A-Z][A-Za-z0-9]{2,39}$'},
                            'role':ROLE,'layout':{'type':'string','enum':['row','column']}}) for g in groups}
    return obj({'background':bg,'groups':obj(group_props)})


def local_schema(groups):
    variants=[]
    for kind in ['row','column','text','button','input','icon','checkbox','separator']:
        props={'id':ID,'kind':{'type':'string','enum':[kind]},'role':ROLE,'style':{'$ref':'#/$defs/style'}}
        if kind in ('row','column','button'):
            props['children']={'type':'array','items':{'$ref':'#/$defs/node'},'minItems':1}
        if kind=='text':props['text']={'type':'string','minLength':1}
        if kind=='icon':props['icon']={'type':'string','enum':sorted(ICONS)}
        if kind=='button':props['layout']={'type':'string','enum':['row','column']}
        if kind in ('button','checkbox'):
            props.update(action=nullable({'type':'string','pattern':'^[A-Za-z][A-Za-z0-9_.-]{0,60}$'}),disabled=nullable({'type':'boolean'}))
        if kind=='checkbox':props['checked']=nullable({'type':'boolean'})
        if kind=='input':
            props.update(placeholder=nullable(STRING),value=nullable(STRING),placeholderColor=nullable(HEX),
                         keyboardType=nullable({'type':'string','enum':['default','phone-pad','numeric','email-address']}),
                         secureTextEntry=nullable({'type':'boolean'}),disabled=nullable({'type':'boolean'}))
        variants.append(obj(props))
    # Exact group keys, not a freely generated list: omission/duplication is impossible in valid wire JSON.
    schema=obj({'groups':obj({g['id']:obj({'style':{'$ref':'#/$defs/style'},
                    'children':{'type':'array','items':{'$ref':'#/$defs/node'},'minItems':1}}) for g in groups})})
    schema['$defs']={'style':style_schema(),'node':{'anyOf':variants}}
    return schema


def verify_wire(value,schema):
    errors=list(Draft202012Validator(schema).iter_errors(value))
    if errors:raise ContractError([issue('wire','STRICT_SCHEMA','/'+ '/'.join(map(str,e.absolute_path)),e.message,e.instance) for e in errors])


def lower_shallow(value,groups,background=None):
    verify_wire(value,shallow_schema(groups,background))
    bg={k:deepcopy(v) for k,v in value['background'].items() if v is not None}
    if background is not None and bg!=background:
        raise ContractError([issue('shallow','BACKGROUND_BATCH_MISMATCH','/background',background,bg)])
    result={'schema':'uniui-shallow-v2','background':bg,'groups':[]}
    for g in groups:
        item=deepcopy(value['groups'][g['id']]);item['component']=g['id'].upper()+item['component']
        result['groups'].append({'id':g['id'],**item})
    return result


def lower_local(value,groups,shallow):
    verify_wire(value,local_schema(groups))
    plan={g['id']:g for g in shallow['groups']};trace=[]
    def style(items,path):
        result={}
        for i,item in enumerate(items):
            key=item['key']
            if key in result:raise ContractError([issue('wire','DUPLICATE_STYLE_KEY',path+'/'+str(i), 'unique style key',key)])
            result[key]=item['value']
        return result
    def node(n,gid,path):
        out={k:deepcopy(v) for k,v in n.items() if k not in ('style','children') and v is not None}
        out['id']=gid+'__'+n['id'];out['style']=style(n['style'],path+'/style')
        trace.append({'path':path,'wire_id':n['id'],'canonical_id':out['id']})
        if 'children' in n:out['children']=[node(c,gid,path+'/children/'+str(i)) for i,c in enumerate(n['children'])]
        return out
    locals_=[]
    for g in groups:
        gid=g['id'];wire=value['groups'][gid]
        root={'id':gid+'__root','kind':plan[gid]['layout'],'role':plan[gid]['role'],
              'style':style(wire['style'],'/groups/'+gid+'/style'),
              'children':[node(c,gid,'/groups/'+gid+'/children/'+str(i)) for i,c in enumerate(wire['children'])]}
        locals_.append({'group_id':gid,'root':root})
    return {'locals':locals_},trace
