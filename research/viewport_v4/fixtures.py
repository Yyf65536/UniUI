from .common import *
from .compiler import compose,compile_rn
from .gates import gate

def main():
 rows=[]
 for p,e in read(OUT/'SOURCES.json').items():
  pre=e['preflight'];sh={'schema':'uniui-shallow-v2','background':{'color':'#ffffff'},'groups':[]};local={'locals':[]}
  for g in pre['groups']:
   gid=g['id'];sh['groups'].append({'id':gid,'component':gid.upper()+'Fixture','role':'fixture','layout':'column'})
   local['locals'].append({'group_id':gid,'root':{'id':gid+'__root','kind':'column','role':'fixture','children':[{'id':gid+'__label','kind':'text','role':'fixture','text':gid[-1],'style':{'fontSize':5,'lineHeight':6,'color':'#111111'}}]}})
  u=compose(sh,local,pre);code,proof=compile_rn(u);folder=OUT/'topology-fixtures-1'/f'page-{p}';folder.mkdir(parents=True,exist_ok=False)
  (folder/'GeneratedScreen.tsx').write_text(code);save(folder/'unified-dsl.json',u);render(folder,u)
  result=gate(u,read(folder/'render/GeneratedScreen.json'));save(folder/'STRONG_GATE.json',result)
  rows.append({'page':p,'passed':result['geometry_check_passed'],'issues':result['issues']});print(rows[-1],flush=True)
 save(OUT/'topology-fixtures-1/SUMMARY.json',{'rows':rows,'purpose':'synthetic topology regression only; not reconstructed page success'})
if __name__=='__main__':main()
