"""Opt-in next wire contract: icon glyph size is explicit, never box-implied.

Does not expand the frozen icon catalogue or modify prior accepted outputs.
The canonical representation and all original validation constraints remain.
"""
from copy import deepcopy
from viewport_v3_live import wire
from viewport_v3.errors import ContractError,issue

def local_schema(groups):
    schema=wire.local_schema(groups)
    icon=next(v for v in schema['$defs']['node']['anyOf'] if v['properties']['kind']['enum']==['icon'])
    extras=deepcopy(wire.style_schema())
    extras['items']['anyOf']=[v for v in extras['items']['anyOf'] if v['properties']['key']['enum'][0] not in ('fontSize','lineHeight','color')]
    icon['properties']['style']=wire.obj({'fontSize':{'type':'number','exclusiveMinimum':0},
        'lineHeight':{'type':'number','exclusiveMinimum':0},'color':wire.HEX,'extras':extras})
    return schema

def lower_local(value,groups,shallow):
    wire.verify_wire(value,local_schema(groups));lowered=deepcopy(value)
    def visit(n):
        if n['kind']=='icon':
            s=n['style']
            if s['lineHeight']<s['fontSize']:
                raise ContractError([issue('wire','ICON_LINE_HEIGHT','/nodes/'+n['id']+'/style/lineHeight',{'minimum':s['fontSize']},s['lineHeight'])])
            n['style']=[{'key':k,'value':s[k]} for k in ('fontSize','lineHeight','color')]+s['extras']
        for child in n.get('children',[]):visit(child)
    for group in lowered['groups'].values():
        for node in group['children']:visit(node)
    return wire.lower_local(lowered,groups,shallow)

def audit_icon_metrics(local):
    issues=[]
    def visit(n,path):
        if n['kind']=='icon':
            s=n.get('style',{})
            for key in ('fontSize','lineHeight','color'):
                if key not in s:issues.append(issue('representation','ICON_METRIC_REQUIRED',path+'/style/'+key,'explicit icon glyph metric; box dimensions do not set glyph size','missing'))
        for i,c in enumerate(n.get('children',[])):visit(c,path+f'/children/{i}')
    for i,g in enumerate(local['locals']):visit(g['root'],f'/locals/{i}/root')
    return issues
