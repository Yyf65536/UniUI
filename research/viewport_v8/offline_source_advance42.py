"""Build fixed20 source-only font-reference evidence, never model requests."""
import subprocess
from viewport_v4.common import ROOT,read,sha,now
from .source_advance_evidence_v1 import inputs,assemble,source_binding,validated_chunk
from .offline_text_advance41 import save,NODE,OUT,OLD

D=OUT/'offline-source-advance42'


def run():
    D.mkdir(exist_ok=False)
    sources=read(OLD/'SOURCES.json');pages=read(OLD/'PROTOCOL.json')['pages'];assert len(pages)==20
    script=ROOT/'research/viewport_v8/measure_text_advance_v1.cjs'
    frozen=read(OLD/'FREEZE.json');assert all(sha(p)==h for p,h in frozen.items())
    bindings={p:source_binding(sources[p]) for p in pages}
    save(D/'PROTOCOL.json',{'created':now(),'pages':pages,'bindings':bindings,
        'source_manifest_sha256':sha(OLD/'SOURCES.json'),'measurement_implementation_sha256':sha(script),
        'adapter_implementation_sha256':sha(ROOT/'research/viewport_v8/source_advance_evidence_v1.py'),
        'new_api_calls':0,'generated_output_inputs':0,'font_search_or_score_selection':False,
        'source_font_known':False,'scope':'four fixed reference settings, source OCR strings only; no performance claim'})
    all_tasks=[];counts={}
    for p in pages:
        rows=inputs(sources[p]);counts[p]=len(rows)
        all_tasks.extend([dict(row,id=p+'/'+row['id']) for row in rows])
    save(D/'INPUTS.json',all_tasks)
    process=subprocess.run([NODE,str(script),str(D/'INPUTS.json'),str(D/'MEASUREMENTS.json')],
        capture_output=True,text=True,timeout=90,cwd=ROOT)
    (D/'process.txt').write_text(process.stdout+process.stderr)
    assert process.returncode==0,'SOURCE_REFERENCE_MEASUREMENT_FAILED'
    measured=read(D/'MEASUREMENTS.json');assert len(measured['rows'])==len(all_tasks)
    summary=[]
    for p in pages:
        rows=[dict(row,id=row['id'].split('/',1)[1]) for row in measured['rows'] if row['id'].startswith(p+'/')]
        assert len(rows)==counts[p]
        evidence=assemble(sources[p],rows,measured['browser_version'])
        validated_chunk(sources[p],sources[p]['preflight']['groups'],evidence)
        assert evidence['binding']==bindings[p]
        save(D/(p+'.json'),evidence)
        summary.append({'page':p,'source_lines':len(rows)//4,'reference_measurements':len(rows),'sha256':sha(D/(p+'.json'))})
    assert all(sha(p)==h for p,h in frozen.items())
    save(D/'RESULTS.json',{'created':now(),'rows':summary,'network_attempts':measured['network_attempts'],
        'new_api_calls':0,'screen_rerenders':0,'historical_files_unchanged':True,
        'not_integrated_into_frozen_runs':True,'online_effectiveness_unverified':True})
    print({'pages':len(summary),'source_lines':sum(r['source_lines'] for r in summary),'measurements':len(all_tasks)})


if __name__=='__main__':run()
