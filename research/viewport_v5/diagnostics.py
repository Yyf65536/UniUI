"""Discriminator-aware wire diagnostics without accepting/repairing bad values."""
from copy import deepcopy
from jsonschema import Draft202012Validator
from viewport_v3.contracts import schema_errors
from .map_wire import local_schema

def diagnose(value,groups):
 schema=local_schema(groups);errors=[]
 # Check envelope/group-root fields once; children get kind-specific checks below.
 envelope=deepcopy(schema)
 for g in envelope['properties']['groups']['properties'].values():g['properties']['children']['items']={}
 errors+=schema_errors(value,envelope,'wire')
 variants={v['properties']['kind']['enum'][0]:v for v in schema['$defs']['node']['anyOf']}
 def visit(node,path):
  if not isinstance(node,dict) or node.get('kind') not in variants:
   errors.append({'stage':'wire','code':'NODE_KIND','path':path+'/kind','actual':node.get('kind') if isinstance(node,dict) else node});return
  variant=deepcopy(variants[node['kind']]);variant['$defs']=schema['$defs']
  if 'children'in variant['properties']:variant['properties']['children']['items']={}
  found=schema_errors(node,variant,'wire')
  for e in found:e['path']=path+e['path']
  errors.extend(found)
  if isinstance(node.get('children'),list):
   for i,c in enumerate(node['children']):visit(c,path+f'/children/{i}')
 if isinstance(value,dict) and isinstance(value.get('groups'),dict):
  for gid,g in value['groups'].items():
   if isinstance(g,dict) and isinstance(g.get('children'),list):
    for i,c in enumerate(g['children']):visit(c,'/groups/'+gid+f'/children/{i}')
 return errors
