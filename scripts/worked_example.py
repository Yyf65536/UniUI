#!/usr/bin/env python3
"""Synthetic saved-response replay through the actual frozen mobile DSL compiler."""
import argparse,json,sys,hashlib,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'research'),str(ROOT/'src')]
from viewport_v3.contracts import check_shallow
from viewport_v8.owned_root_wire import validate,schema
from mobile_feedback_v17.compiler import compose,compile_rn
p=argparse.ArgumentParser();p.add_argument('--output',type=Path,default=ROOT/'outputs/example');p.add_argument('--render',action='store_true');a=p.parse_args()
out=a.output.resolve();out.mkdir(parents=True,exist_ok=True)
fixture=ROOT/'examples/synthetic'
def read(n):return json.loads((fixture/n).read_text())
def save(n,v):(out/n).write_text(json.dumps(v,indent=2)+'\n')
perception=read('perception.json');pre=perception['preflight'];entry={'preflight':pre}
shallow=read('saved_shallow.json');wire=read('saved_local.json')
assert check_shallow(shallow,pre['groups'])['valid']
report=validate(wire,pre['groups'],shallow,entry)
save('validation.json',report);assert report['pipeline_valid'],report['issues']
save('local.schema.json',schema(pre['groups'],entry))
dsl=compose(shallow,report['canonical'],pre)
code,trace=compile_rn(dsl)
save('unified-dsl.json',dsl);save('compiler-trace.json',trace)
(out/'GeneratedScreen.tsx').write_text(code)
assert trace['node_count']==3 and trace['named_components']==['G01Continue']
assert 'onAction?.("continue")' in code and 'Continue' in code
result={'pipeline_valid':True,'node_count':3,'named_components':['G01Continue'],'new_model_calls':0,'fixture':'synthetic, manually authored saved responses','scope':'frozen mobile validation/composition/compiler, no benchmark generation'}
if a.render:
 subprocess.run(['node','renderers/html-render.js',str(fixture/'source.html'),'--output-dir',str(out/'reference'),'--width','320','--height','160'],cwd=ROOT,check=True)
 subprocess.run(['node','renderers/expo-render.js',str(out/'GeneratedScreen.tsx'),'--expo-dir','renderers/expo-runner','--output-dir',str(out/'rn'),'--width','320','--height','160','--timeout','120000'],cwd=ROOT,check=True)
 subprocess.run([sys.executable,'scripts/score_example.py',str(out/'reference/source.png'),str(out/'rn/GeneratedScreen.png'),'--output',str(out/'scores.json')],cwd=ROOT,check=True)
 (out/'source.png').write_bytes((out/'reference/source.png').read_bytes())
save('result.json',result);print(json.dumps(result))
