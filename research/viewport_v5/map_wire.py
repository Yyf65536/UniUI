"""Legacy-friendly style maps with exactly the same canonical constraints.

OpenAI strict output used sparse arrays plus a special icon object. Legacy
models mixed these encodings. Here every style is one typed closed property
map. No numeric coercion, permissive parsing or undeclared field acceptance.
"""
from copy import deepcopy
from viewport_v3_live import wire
from viewport_v3.contracts import local_schema as canonical_schema
from viewport_v4 import strict_wire

def local_schema(groups):
 schema=wire.local_schema(groups)
 styles=deepcopy(canonical_schema([g['id'] for g in groups])['$defs']['node']['properties']['style'])
 schema['$defs']['style']=styles
 for v in schema['$defs']['node']['anyOf']:
  kind=v['properties']['kind']['enum'][0]
  if kind in ('text','input','icon'):
   v['properties']['style']=deepcopy(styles);v['properties']['style']['required']=['fontSize','lineHeight','color']
 return schema

def lower_local(value,groups,shallow):
 wire.verify_wire(value,local_schema(groups));value=deepcopy(value)
 def style(s):return [{'key':k,'value':v} for k,v in s.items()]
 def visit(n):
  if n['kind']=='icon':n['style']={k:n['style'][k] for k in ('fontSize','lineHeight','color')}|{'extras':style({k:v for k,v in n['style'].items() if k not in ('fontSize','lineHeight','color')})}
  else:n['style']=style(n['style'])
  for c in n.get('children',[]):visit(c)
 for g in value['groups'].values():
  g['style']=style(g['style'])
  for c in g['children']:visit(c)
 return strict_wire.lower_local(value,groups,shallow)
