"""Check archived stage coverage, width arithmetic, render parity and v2 split."""
from pathlib import Path
from collections import Counter, defaultdict
import math
from viewport_v4.common import ROOT,read,sha,now
from viewport_v4.live import ocr_evidence
from .source_singleline_capacity_v2 import prepare,evaluate
from .offline_preaccept_capacity49 import D,OUT,OLD
from .offline_branch_capacity46 import save


def run():
    protocol,result=read(D/'PROTOCOL.json'),read(D/'RESULTS.json')
    assert all(sha(f)==h for f,h in protocol['inputs'].items())
    sources=read(OLD/'SOURCES.json');formal=read(OLD/'PROTOCOL.json')
    expected={(m,p,'formal',f'local-{i:02d}') for m in formal['models'] for p in formal['pages']
              for i in range(1,math.ceil(len(sources[p]['preflight']['groups'])/3)+1)}
    expected|={('gpt-5.6-terra',p,b,f'local-{i:02d}') for b in ('probe37','probe44') for p in ('373','21')
               for i in range(1,math.ceil(len(sources[p]['preflight']['groups'])/3)+1)}
    assert len(result['stages'])==len(expected)==148
    assert {(s['model'],s['page'],s['batch'],s['stage']) for s in result['stages']}==expected
    measured=read(D/'MEASUREMENTS.json');assert measured['network_attempts']==0
    tasks=read(D/'MEASUREMENT_INPUTS.json');assert len(tasks)==len(measured['rows'])==1223
    captures={}
    for r in read(OLD/'FINAL_WITHIN_MODEL_AUDIT.v1.json')['rows']:
        if r['arm']=='raw' and r.get('render_folder'):
            captures[r['model'],r['page'],'formal']=Path(r['render_folder'])/'render/GeneratedScreen.json'
    for b,name in [('probe37','openai-unified-probe37'),('probe44','openai-source-advance-probe44')]:
        for page in ('373','21'):captures['gpt-5.6-terra',page,b]=OUT/name/('page-'+page)/'render/GeneratedScreen.json'
    cap={k:read(p) for k,p in captures.items()}
    classified=[];parity=[];index=0;summary=defaultdict(Counter);affected=defaultdict(set)
    for stage in result['stages']:
        assert [a['attempt'] for a in stage['attempts']]==[1,2]
        key=stage['model'],stage['page'],stage['batch']
        out={k:stage[k] for k in ('model','page','batch','stage','historical_accepted_attempt')};out['attempts']=[]
        for attempt in stage['attempts']:
            if attempt['capacity'] is None:
                out['attempts'].append({k:attempt[k] for k in ('attempt','status','capacity')});continue
            original=read(Path(attempt['diagnostic']));assert original['pipeline_valid']
            prepared=prepare(original['canonical'],ocr_evidence(sources[stage['page']]))
            prefix=str(index)+'/';index+=1
            selected=[dict(r,id=r['id'].split('/',1)[1]) for r in measured['rows'] if r['id'].startswith(prefix)]
            expected_tasks=[dict(t,id=prefix+t['id']) for t in prepared['tasks']]
            assert expected_tasks==[t for t in tasks if t['id'].startswith(prefix)]
            d=evaluate(prepared,{'network_attempts':0,'rows':selected})
            old=attempt['capacity'];assert d['original_symmetric_width_issues']==old['issues']
            records={r['node']:r for r in old['records']}
            for r in d['records']:
                assert r==records[r['node']]
                if r['status']=='measured':
                    expected_error=abs(r['advance']-(r['source_box'][2]-r['source_box'][0]))/2
                    assert expected_error==r['best_single_line_edge_error']
                    assert r['necessary_edge_condition_pass']==(expected_error<=12)
            label='excessive_advance' if d['issues'] else 'source_box_review' if d['source_binding_review'] else 'necessary_condition_only'
            out['attempts'].append({'attempt':attempt['attempt'],'status':label,'capacity':d})
            bucket=summary[stage['model']+'/'+stage['batch']]
            bucket[f"attempt{attempt['attempt']}_{label}"]+=1
            bucket['oversize_nodes']+=len(d['issues']);bucket['underfill_review_nodes']+=len(d['source_binding_review'])
            if attempt['attempt']==stage['historical_accepted_attempt'] and d['issues']:affected[stage['model']+'/'+stage['batch']].add(stage['page'])
            if key in cap and attempt['attempt']==stage['historical_accepted_attempt']:
                fragments={r['id']:r['lineBoxes'] for r in cap[key]['diagnostics']['dslTextFragments']}
                for r in d['records']:
                    if r['status']!='measured' or len(fragments.get(r['node'],[]))!=1:continue
                    b=fragments[r['node']][0];error=abs((b[2]-b[0])-r['advance'])
                    assert error<=1/32,(key,r['node'],error)
                    parity.append({'model':stage['model'],'page':stage['page'],'batch':stage['batch'],'node':r['node'],'error':error})
        classified.append(out)
    assert len(parity)>500
    histories={}
    for path in [OLD/'FREEZE.json',OUT/'openai-unified-probe37/FREEZE.json',OUT/'openai-source-advance-probe44/FREEZE.json',
                 OUT/'offline-branch-width47/FREEZE.json',OUT/'offline-wrapper-translation48/FREEZE.json',
                 ROOT/'outputs/uniform-viewport20-3model-20261103/UPSTREAM_FREEZE.json']:
        bindings=read(path);bindings=bindings.get('bindings',bindings)
        assert all(sha(f)==h for f,h in bindings.items());histories[str(path)]=len(bindings)
    bindings={str(p):sha(p) for p in [Path(__file__),ROOT/'research/viewport_v8/source_singleline_capacity_v2.py',
                                     D/'PROTOCOL.json',D/'RESULTS.json',D/'MEASUREMENTS.json']}
    bindings.update({str(p):sha(p) for p in captures.values()})
    save(D/'CLASSIFIED_DIAGNOSTICS.v2.json',{'created':now(),'stages':classified,'summary':{k:dict(v) for k,v in summary.items()},
        'historically_accepted_pages_with_excessive_advance':{k:sorted(v) for k,v in affected.items()},
        'not_an_acceptance_gate':True,'historical_results_unchanged':True,'new_api_calls':0,'bindings':bindings})
    save(D/'AUDIT_REPORT.json',{'created':now(),'expected_local_stages':148,'saved_canonical_attempts':index,
        'measured_nodes':len(tasks),'capture_width_parity':{'n':len(parity),'max_error':max(r['error'] for r in parity),'rows':parity},
        'original_symmetric_arithmetic_preserved':True,'underfill_separated_not_hidden':True,
        'historical_hash_counts':histories,'new_api_calls':0,'new_renders':0,'no_new_success_rate':True,'bindings':bindings})
    print({'stages':148,'canonical_attempts':index,'parity_nodes':len(parity),'max_error':max(r['error'] for r in parity)})
    print({k:dict(v) for k,v in summary.items()})


if __name__=='__main__':run()
