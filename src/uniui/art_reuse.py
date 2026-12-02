"""Re-key saved artwork by stable DSL leaf ID, preserving component bodies.

Source witnesses add text and shift numbered keys. This adapter prevents new art
sampling from confounding a perception-only repair. Only generated wrappers and
their private imports are removed; every retained model initializer is identical.
"""
import hashlib
import json
from pathlib import Path
import subprocess

from .dsl_execution import _inspect_source


TRANSFORM=r'''
const fs=require('node:fs'),ts=require(process.argv[1]);
const {source,mapping}=JSON.parse(fs.readFileSync(0,'utf8'));
const f=ts.createSourceFile('saved.tsx',source,ts.ScriptTarget.Latest,true,ts.ScriptKind.TSX);
if(f.parseDiagnostics.length)throw Error('ART_REUSE_PARSE');
let found=0;const out=[],kept=[];
for(const s of f.statements){
 if(ts.isImportDeclaration(s)&&s.importClause){
  const ids=[];if(s.importClause.name)ids.push(s.importClause.name.text);
  const bindings=s.importClause.namedBindings;
  if(bindings){if(ts.isNamespaceImport(bindings))ids.push(bindings.name.text);
   else for(const e of bindings.elements)ids.push(e.name.text);}
  if(ids.length&&ids.every(x=>x.startsWith('__UniUI')))continue;
 }
 if(ts.isFunctionDeclaration(s)&&s.name?.text==='GeneratedComponent'&&
    s.modifiers?.some(m=>m.kind===ts.SyntaxKind.DefaultKeyword))continue;
 if(ts.isVariableStatement(s)&&s.declarationList.declarations.some(d=>d.name.getText(f)==='regions')){
  if(s.declarationList.declarations.length!==1)throw Error('ART_REUSE_REGISTRY_STATEMENT');
  const d=s.declarationList.declarations[0];let obj=d.initializer;
  while(ts.isAsExpression(obj)||ts.isParenthesizedExpression(obj))obj=obj.expression;
  if(!ts.isObjectLiteralExpression(obj))throw Error('ART_REUSE_NOT_LITERAL');
  const properties=new Map();
  for(const p of obj.properties){
   if(!ts.isPropertyAssignment(p)||!ts.isStringLiteral(p.name))throw Error('ART_REUSE_PROPERTY');
   if(properties.has(p.name.text))throw Error('ART_REUSE_DUPLICATE');
   properties.set(p.name.text,p);
  }
  const entries=[];
  for(const [oldKey,newKey] of Object.entries(mapping)){
   const p=properties.get(oldKey);if(!p)throw Error('ART_REUSE_KEY_MISSING:'+oldKey);
   const body=source.slice(p.name.end,p.end);
   entries.push(JSON.stringify(newKey)+body);kept.push({old_key:oldKey,new_key:newKey,initializer:body});
  }
  out.push('export const regions = {\n'+entries.join(',\n')+'\n} as const;');found++;
 }else out.push(source.slice(s.getStart(f),s.end));
}
if(found!==1)throw Error('ART_REUSE_REGISTRY_COUNT');
process.stdout.write(JSON.stringify({code:out.join('\n'),kept}));
'''


def reuse_art(source,before,after,root:Path,*,allow_translation=False):
    old={l['source_id']:l for l in before['leaves'] if l['render_mode']=='model'}
    mapping={}
    for leaf in after['leaves']:
        if leaf['render_mode']!='model':continue
        original=old.get(leaf['source_id'])
        if original is None:raise ValueError('ART_REUSE_NEW_MODEL_LEAF:'+leaf['source_id'])
        first = 2 if allow_translation else 0
        if original['local_box'][first:]!=leaf['local_box'][first:]:raise ValueError('ART_REUSE_CHANGED_ART_BOX')
        mapping[original['key']]=leaf['key']
    parser=root/'renderers/expo-runner/node_modules/typescript'
    res=subprocess.run(['node','-e',TRANSFORM,str(parser)],input=json.dumps({'source':source,'mapping':mapping}),
                       text=True,capture_output=True,timeout=30)
    if res.returncode:raise ValueError('ART_REUSE_FAILED:'+res.stderr[-1000:])
    data=json.loads(res.stdout)
    _inspect_source(data['code'],allow_bound_arrows=True,allow_static_aliases=True)
    proof={'source_sha256':hashlib.sha256(source.encode()).hexdigest(),
        'art_sha256':hashlib.sha256(data['code'].encode()).hexdigest(),'mapping':mapping,
        'retained_initializers':[{k:v for k,v in row.items() if k!='initializer'}|
            {'sha256':hashlib.sha256(row['initializer'].encode()).hexdigest()} for row in data['kept']],
        'removed_model_keys':sorted({l['key'] for l in old.values()}-set(mapping)),
        'allow_translation':allow_translation,
        'policy':'Rekey/filter registry by stable source ID; retained initializer text unchanged. Removed wrappers recompiled. No fresh artwork generation.'}
    return data['code'],proof
