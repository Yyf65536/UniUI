"""Compile accepted canonical outputs and typecheck without a native run."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
from viewport_v4.common import ROOT,read,save,sha
from .method_v17 import enable_typography
from .compiler_native_v17 import compile_rn


def run_check(run,output,node):
    enable_typography();protocol=read(run/'PROTOCOL.json');output.mkdir(parents=True,exist_ok=True)
    assert all(sha(f)==h for f,h in protocol['input_bindings'].items())
    jobs=[];pending=[];failed=[]
    for model in protocol['models']:
        for page in protocol['pages']:
            result_file=run/model/'full'/f'page-{page}'/'RESULT.json'
            if not result_file.exists():pending.append([model,page]);continue
            result=read(result_file)
            if result['status']!='rendered':failed.append([model,page,result['status']]);continue
            jobs.append((model,page,result_file,Path(result['folder'])/'unified-dsl.json'))
    def one(job):
        model,page,result_file,dsl_file=job;folder=output/model/page;folder.mkdir(parents=True,exist_ok=True)
        record=folder/'RESULT.json'
        if record.exists():
            old=read(record);assert old['dsl_sha256']==sha(dsl_file) and old['html_result_sha256']==sha(result_file)
            assert sha(old['typescript_source'])==old['typescript_sha256'];return old
        code,proof=compile_rn(read(dsl_file));source=folder/'GeneratedScreen.tsx'
        assert not source.exists();source.write_text(code)
        save(folder/'COMPILE_PROOF.json',proof)
        check=folder/'TYPECHECK.json'
        subprocess.run([node,str(ROOT/'research/viewport_v8/rn_typecheck_readonly.cjs'),str(source),str(check)],check=True,capture_output=True,text=True,timeout=120)
        typed=read(check);row=dict(model=model,page=page,dsl=str(dsl_file),dsl_sha256=sha(dsl_file),
            html_result=str(result_file),html_result_sha256=sha(result_file),typescript_source=str(source),typescript_sha256=sha(source),
            typecheck_pass=typed['typecheck_pass'],diagnostics=typed['diagnostics'],check=str(check),check_sha256=sha(check),
            native_rendered=False,generated_code_executed=False)
        save(record,row);print(model,page,'RN typecheck',row['typecheck_pass'],flush=True);return row
    with ThreadPoolExecutor(max_workers=2) as pool:rows=list(pool.map(one,jobs))
    save(output/'SUMMARY.json',dict(planned=len(protocol['pages'])*len(protocol['models']),checked=len(rows),
        passed=sum(r['typecheck_pass'] for r in rows),failed_typechecks=sum(not r['typecheck_pass'] for r in rows),
        pending=pending,unavailable_html=failed,rows=rows,
        bindings={str(f):sha(f) for f in (Path(__file__).resolve(),Path(__file__).with_name('compiler_native_v17.py'),ROOT/'research/viewport_v8/rn_typecheck_readonly.cjs')},
        limit='Read-only TypeScript verification of the generated RN components under the existing Expo configuration. No native render, backend parity, source-visual fidelity or responsive-behavior claim. Canvas paint adapters are not visual-tested here.'))
    print(dict(checked=len(rows),passed=sum(r['typecheck_pass'] for r in rows),pending=len(pending)),flush=True)


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('run',type=Path);p.add_argument('output',type=Path);p.add_argument('node');a=p.parse_args();run_check(a.run.resolve(),a.output.resolve(),a.node)
