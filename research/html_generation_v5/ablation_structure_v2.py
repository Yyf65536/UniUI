"""First-response structural-repair ablation and executable-IR audit, offline."""
from pathlib import Path
from collections import Counter
from datetime import datetime,timezone
from .ablation_paths_v2 import factorial_root, supplemental_roots, budget_root, repeat_factorial_root
from viewport_v4.common import ROOT,read,save,sha
from .compiler_v6 import compile_rn
from .method_v11 import enable_typography
from .ablation_report_v2 import funding_interruption

OUT=ROOT/'outputs/html20-ablation-structure-funding-v1-20261110'
FULL=factorial_root(1,1)


def main():
    enable_typography();OUT.mkdir(exist_ok=True);p=read(FULL/'PROTOCOL.json');cases=read(p['sources']);rows=[]
    for m in p['models']:
        for page in p['pages']:
            first=[];inputs=[]
            for g in cases[page]['entry']['preflight']['groups']:
                f=FULL/m/'groups'/page/'dsl'/g['id']/'FIRST.json'
                if f.exists():inputs.append(f)
                first.append((g['id'],read(f) if f.exists() else dict(status='not_run')))
            invalid=[gid for gid,r in first if r['status']!='accepted' or r.get('attempt')!=1]
            fullfile=FULL/m/'full'/f'page-{page}/RESULT.json';actual=read(fullfile) if fullfile.exists() else dict(status='not_run')
            if fullfile.exists():inputs.append(fullfile)
            result=dict(actual) if not invalid else dict(status='failed',reason='FIRST_STRUCTURAL_RESPONSE_INVALID_WITHOUT_REPAIR',groups=invalid)
            interrupted=funding_interruption(m,page,'g1c1_full',fullfile,actual)
            if any(value['status']=='not_run' for _,value in first):result=dict(status='not_run',reason='FIRST_RESPONSE_NOT_YET_AVAILABLE')
            if interrupted:result=dict(status='suspended_funding',reason='UPSTREAM_PROTOCOL_INCOMPLETE',funding_interruption_records=interrupted)
            result.update(counterfactual_replay=True,new_api_calls=0,selection='Same first responses, no resampling. A page with any invalid first group fails without structural correction; otherwise reuse its unchanged complete pipeline result.',
                          input_bindings={str(f):sha(f) for f in inputs})
            dest=OUT/m/f'page-{page}';dest.mkdir(parents=True,exist_ok=True);save(dest/'RESULT.json',result)
            rows.append(dict(model=m,page=page,first_pass_group_valid=sum(r['status']=='accepted' and r.get('attempt')==1 for _,r in first),groups=len(first),
                             structurally_recovered_groups=sum(r['status']=='accepted' and r.get('attempt')==2 for _,r in first),no_repair_status=result['status'],with_repair_status=actual['status']))
    structures=[]
    for g,c in [(1,1),(1,0),(0,1),(0,0)]:
        run=factorial_root(g,c)
        for m in p['models']:
            for page in p['pages']:
                f=run/m/'full'/f'page-{page}/RESULT.json'
                if not f.exists():continue
                r=read(f)
                if r['status']!='rendered':continue
                dslfile=Path(r['folder'])/'unified-dsl.json';dsl=read(dslfile);code,proof=compile_rn(dsl)
                kinds=Counter();depth=[]
                def visit(n,d):
                    kinds[n['kind']]+=1;depth.append(d)
                    for child in n.get('children',[]):visit(child,d+1)
                for component in dsl['components']:visit(component['root'],0)
                assert sum(kinds.values())==proof['node_count']
                structures.append(dict(g=g,c=c,model=m,page=page,dsl=str(dslfile),dsl_sha256=sha(dslfile),node_kinds=dict(kinds),max_depth=max(depth),components=len(dsl['components']),rn_compile_nodes=proof['node_count'],protocol_complete=not funding_interruption(m,page,f'g{g}c{c}_full',f,r),
                    operational_intermediate=True,native_rendered=False,semantic_hierarchy_ground_truth_validated=False))
    save(OUT/'SUMMARY.json',dict(created_utc=datetime.now(timezone.utc).isoformat(),rows=rows,structures=structures,new_api_calls=0,
        limitation='This ablation replays the exact first samples and removes structural correction; it is not an independent generation replicate. Structural validity/depth and node-preserving compilation are not source-ground-truth semantic accuracy.'))
    print('STRUCTURE_ABLATION_COMPLETE',len(rows),len(structures),flush=True)


if __name__=='__main__':main()
