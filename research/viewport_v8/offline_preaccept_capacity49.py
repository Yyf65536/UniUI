"""Replay proposed source-width diagnostics on every saved local-stage response.

Fixed20 GLM/DeepSeek pages and both closed two-page OpenAI probes. Missing
responses, structural rejections and measurable canonical drafts stay separate.
No model call, corrected draft, acceptance rewrite or fresh render is produced.
"""
from pathlib import Path
from collections import Counter, defaultdict
import math, subprocess
from viewport_v4.common import ROOT,read,sha,now
from viewport_v4.live import ocr_evidence
from .source_singleline_capacity_v1 import prepare,evaluate
from .offline_branch_capacity46 import save, NODE

OUT=ROOT/'outputs/viewport-v8-repair-ablation-20261105'
OLD=OUT/'fixed20-within-model-study-18-inputbinding1'
D=OUT/'offline-preaccept-capacity49'


def run():
    D.mkdir(exist_ok=False)
    sources=read(OLD/'SOURCES.json');protocol=read(OLD/'PROTOCOL.json')
    pages=[{'model':m,'page':p,'batch':'formal','folder':OLD/m/'full'/('page-'+p)}
           for m in protocol['models'] for p in protocol['pages']]
    for batch,path in [('probe37',OUT/'openai-unified-probe37'),('probe44',OUT/'openai-source-advance-probe44')]:
        pages += [{'model':'gpt-5.6-terra','page':p,'batch':batch,'folder':path/('page-'+p)} for p in ('373','21')]
    impl=ROOT/'research/viewport_v8/measure_text_advance_v1.cjs'
    files=[Path(__file__),impl,OLD/'SOURCES.json',OLD/'PROTOCOL.json',
           ROOT/'research/viewport_v8/source_singleline_capacity_v1.py',
           ROOT/'research/viewport_v8/source_context_binding_v1.py',
           ROOT/'research/viewport_v6/compiler.py']
    inputs={str(f):sha(f) for f in files};stages=[];all_tasks=[];work=[]
    for page in pages:
        folder=page['folder'];entry=sources[page['page']];evidence=ocr_evidence(entry)
        for index in range(1,math.ceil(len(entry['preflight']['groups'])/3)+1):
            dest=folder/f'local-{index:02d}'
            stage={k:page[k] for k in ('model','page','batch')}
            stage.update(stage=dest.name,attempts=[],historical_accepted_attempt=None)
            stages.append(stage)
            accepted=read(dest/'ACCEPTED.json') if (dest/'ACCEPTED.json').exists() else None
            if accepted:
                inputs[str(dest/'ACCEPTED.json')]=sha(dest/'ACCEPTED.json')
                stage['historical_accepted_attempt']=accepted['attempt']
            for attempt in (1,2):
                dp=dest/f'v{attempt}.DIAGNOSTICS.json';raw=dest/f'v{attempt}.txt'
                if not dp.exists():
                    status='response_saved_without_diagnostics' if raw.exists() else 'no_response_saved'
                    if raw.exists():inputs[str(raw)]=sha(raw)
                    stage['attempts'].append({'attempt':attempt,'status':status,'capacity':None});continue
                inputs[str(dp)]=sha(dp)
                if raw.exists():inputs[str(raw)]=sha(raw)
                d=read(dp)
                row={'attempt':attempt,'status':'structural_rejected','historical_pipeline_valid':d['pipeline_valid'],
                     'historical_issues':d.get('issues',[]),'capacity':None,'diagnostic':str(dp)}
                stage['attempts'].append(row)
                if not d['pipeline_valid']:
                    continue
                canonical=d['canonical'];assert canonical is not None
                if accepted and accepted['attempt']==attempt:assert canonical==accepted['canonical']
                prepared=prepare(canonical,evidence);prefix=str(len(work))+'/'
                all_tasks.extend([dict(t,id=prefix+t['id']) for t in prepared['tasks']])
                work.append((row,prepared,prefix))
    save(D/'PROTOCOL.json',{'created':now(),'planned_pages':44,'fixed20':protocol['pages'],'inputs':inputs,
        'new_api_calls':0,'screen_rerenders':0,'historical_acceptance_changes':False,
        'single_line_horizontal_edge_limit':12,'condition_is_necessary_only':True,
        'all_saved_attempts_examined':True,'no_budget_or_retry_change':True})
    save(D/'MEASUREMENT_INPUTS.json',all_tasks)
    process=subprocess.run([NODE,str(impl),str(D/'MEASUREMENT_INPUTS.json'),str(D/'MEASUREMENTS.json')],
                           cwd=ROOT,capture_output=True,text=True,timeout=90)
    (D/'process.txt').write_text(process.stdout+process.stderr)
    assert process.returncode==0,'OFFLINE_MEASUREMENT_FAILED'
    measured=read(D/'MEASUREMENTS.json');assert measured['network_attempts']==0 and len(measured['rows'])==len(all_tasks)
    for row,prepared,prefix in work:
        selected=[dict(r,id=r['id'].split('/',1)[1]) for r in measured['rows'] if r['id'].startswith(prefix)]
        diagnostic=evaluate(prepared,{'network_attempts':0,'rows':selected})
        row.update(status='capacity_conflict' if diagnostic['issues'] else 'necessary_width_condition_only_pass',capacity=diagnostic)
    summary=defaultdict(Counter);page_issues=defaultdict(set)
    for stage in stages:
        key=stage['model']+'/'+stage['batch'];c=summary[key];c['planned_local_stages']+=1
        for row in stage['attempts']:
            c[f"attempt{row['attempt']}_{row['status']}"]+=1
            if row['capacity']:
                c['measured_nodes_all_saved_attempts']+=sum(r['status']=='measured' for r in row['capacity']['records'])
                c['width_conflict_nodes_all_saved_attempts']+=len(row['capacity']['issues'])
            if row['attempt']==stage['historical_accepted_attempt'] and row['status']=='capacity_conflict':
                c['historically_accepted_stages_with_capacity_conflict']+=1
                page_issues[key].add(stage['page'])
    for k,ids in page_issues.items():summary[k]['historically_accepted_pages_with_capacity_conflict']=len(ids)
    assert all(sha(f)==h for f,h in inputs.items())
    save(D/'RESULTS.json',{'created':now(),'stages':stages,'summary':{k:dict(v) for k,v in summary.items()},
        'affected_historically_accepted_page_ids':{k:sorted(v) for k,v in page_issues.items()},
        'measured_tasks':len(all_tasks),'new_api_calls':0,'screen_rerenders':0,
        'historical_results_unchanged':True,'no_new_success_rate':True,
        'limits':'Saved local-stage replay only. Structural rejections are not reinterpreted as width failures. A necessary-width pass is not rendering, layout or page success. OCR binding uncertainty remains. No hypothetical corrected response is counted.'})
    print({k:dict(v) for k,v in summary.items()})


if __name__=='__main__':run()
