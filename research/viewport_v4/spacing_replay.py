"""Finite spacing-only repair, never changes text, tree, typography or actions.

373: available horizontal line budget. 21: total vertical spacing budget.
Candidates are predetermined, not selected by visual score. First strict pass
is retained; every failed candidate and render stays on disk.
"""
from copy import deepcopy
from .common import *
from viewport_v3_bounded.compiler import compile_validated
from viewport_v3.pipeline import evidence_binding,compose
from viewport_v3_live.geometry_gate import inventory

def main():
    source=B/'geometry-feedback-1';sources=read(source/'SOURCES.json');rows=[]
    for page,gid,axis,factors in [('373','g01','horizontal',[0.5]),('21','g07','vertical',[0.0])]:
        entry=sources[page];groups=entry['preflight']['groups'];canvas=entry['preflight']['canvas']
        sh=read(source/f'page-{page}/shallow.json');original=read(source/f'page-{page}/local.json')
        for attempt,factor in enumerate(factors,1):
            folder=OUT/'spacing-replay-1'/f'page-{page}'/f'candidate-{attempt}';folder.mkdir(parents=True,exist_ok=False)
            local=deepcopy(original);root=next(x['root'] for x in local['locals'] if x['group_id']==gid)
            before=deepcopy(root);ops=[]
            # Only the offending container's top-level spacing is modified.
            keys=('gap','paddingLeft','paddingRight') if axis=='horizontal' else ('gap','paddingTop','paddingBottom')
            for key in keys:
                if key in root.get('style',{}):
                    old=root['style'][key];root['style'][key]=old*factor
                    ops.append({'node':root['id'],'key':key,'old':old,'new':root['style'][key]})
            stripped=deepcopy(root)
            for op in ops:stripped['style'][op['key']]=op['old']
            assert stripped==before and inventory(root)==inventory(before)
            code,proof,norm=compile_validated(sh,local,groups,canvas,response_binding=evidence_binding(groups,canvas))
            unified,_=compose(sh,local,groups,canvas)
            save(folder/'local.json',local);save(folder/'unified-dsl.json',unified);save(folder/'COMPILE_PROOF.json',proof)
            save(folder/'PATCH.json',{'operations':ops,'all_other_bytes_semantically_unchanged':True,'no_font_or_text_changes':True})
            (folder/'GeneratedScreen.tsx').write_text(code)
            result=render(folder,unified)
            row={'page':page,'folder':str(folder),'passed':result['geometry_check_passed'],'issues':result['issues'],'api_calls':0}
            print(page,row['passed'],len(row['issues']),flush=True)
            rows.append(row)
            if row['passed']:break
    save(OUT/'spacing-replay-1/SUMMARY.json',{'rows':rows,'preservation':verify()})
if __name__=='__main__':main()
