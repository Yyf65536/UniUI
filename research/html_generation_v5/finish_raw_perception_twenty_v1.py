"""Audit raw-detector inputs and compare all original20 outcomes, without API calls."""
from pathlib import Path
from datetime import datetime,timezone
from collections import Counter
from urllib.parse import quote
import json,os,subprocess,sys
from viewport_v4.common import ROOT,read,save,sha
from paper_pipeline_html_v1.generation_summary import compare
from paper_pipeline_v1.requests import official_body,legacy_messages
from .raw_perception_baseline_v1 import OUT as PILOT_RUN,PAGES as PILOT,MODELS,request

RUN=ROOT/'outputs/html20-raw-perception-full20-20261110'
PAGES=read(RUN/'PROTOCOL.json')['pages']
OUT=ROOT/'outputs/html20-raw-perception-full20-comparison-20261110'
NODE='/Applications/ChatGPT.app/Contents/Resources/cua_node/bin/node'


def main():
    OUT.mkdir(exist_ok=False)
    p=read(RUN/'PROTOCOL.json');inputs=read(p['raw_inputs']);rows=[];audits=[]
    for model in MODELS:
        for page in PAGES:
            mapping=p['result_mapping'][model][page];f=Path(mapping['result_file']);folder=f.parent
            if mapping['reused']:assert sha(f)==mapping['sha256']
            r=read(f)
            rows.append(dict(model=model,page=page,arm='raw_perception',render_status=r['status'],render_folder=r.get('folder'),result_file=str(f),result_sha256=sha(f),failure=r.get('reason')))
            body,images=request(model,inputs[page]);wire=official_body(body)['input'] if model.startswith('gpt-') else legacy_messages(body)
            expected=[x['text'] for msg in wire for x in msg['content'] if 'text' in x]
            for f in folder.glob('calls/*.request.json'):
                actual=read(f);assert actual['prompt']==expected and actual['images']==images
                assert actual['max_output_tokens']==p['wire_max_tokens'][model]
                audits.append(dict(model=model,page=page,request=str(f),sha256=sha(f),native_input_exact_match=True,one_original_image=True))
    save(OUT/'ACTUAL_INPUT_AUDIT.json',dict(status='passed',requests_checked=len(audits),checks=audits))
    manifest=OUT/'METRIC_INPUT.json';save(manifest,dict(rows=rows,sources=p['sources_for_evaluation_only']))
    subprocess.run([sys.executable,str(ROOT/'outputs/html-paper-v1-matched-metrics-20261109/measure_html.py'),str(manifest),str(OUT/'metrics')],check=True)
    raw_rows=read(OUT/'metrics/RESULTS.json')['rows']
    image_file=ROOT/'outputs/html20-image-only-full20-comparison-20261110/COMPARISON.json';image_report=read(image_file)
    prior_file=ROOT/'outputs/html20-v11-review-20261110/complete_SUMMARY.json';prior=read(prior_file)
    existing=[r for r in prior['rows'] if r['page'] in PAGES and r['arm'] in ['raw','generated','full','direct_initial','direct_groups']]
    all_rows=raw_rows+image_report['rows']+existing;models=[]
    for model in MODELS:
        arm=lambda a:{r['page']:r for r in all_rows if r['model']==model and r['arm']==a}
        comparisons={name:compare(arm(a),arm(b)) for name,a,b in [
            ('raw_perception_vs_image_only','raw_perception','image_only'),
            ('full_vs_raw_perception','full','raw_perception'),
            ('curated_html_vs_raw_perception','direct_groups','raw_perception'),
            ('full_vs_curated_html','full','direct_groups'),
            ('full_vs_image_only','full','image_only')]}
        models.append(dict(model=model,planned=len(PAGES),success_by_arm={a:sum(r['render_status']=='rendered' for r in arm(a).values()) for a in ['image_only','raw_perception','direct_groups','full']},comparisons=comparisons))
    events=[json.loads(s) for ledger_root in [PILOT_RUN,RUN] for f in ledger_root.rglob('requests.jsonl') for s in f.read_text().splitlines()]
    starts={e['request_id'] for e in events if e['event']=='started'};ends={e['request_id'] for e in events if e['event'] in ['completed','failed']};assert not starts-ends
    usage=[]
    for model in MODELS:
        subset=[e for e in events if e['model']==model];terms=[e for e in subset if e['event'] in ['completed','failed']];known=[e['usage'] for e in terms if isinstance(e.get('usage'),dict)]
        usage.append(dict(model=model,physical_calls=sum(e['event']=='started' for e in subset),terminal_counts=dict(Counter(e['event'] for e in terms)),input_tokens=sum(u.get('input_tokens',u.get('prompt_tokens',0)) for u in known),output_tokens=sum(u.get('output_tokens',u.get('completion_tokens',0)) for u in known),attempts_with_unknown_usage=sum(not isinstance(e.get('usage'),dict) for e in terms),billed_cost_usd=None))
    report=dict(created_utc=datetime.now(timezone.utc).isoformat(),pages=PAGES,models=models,rows=raw_rows,comparison_rows=image_report['rows']+existing,
        unique_physical_calls_including_pilot=len(starts),new_extension_physical_calls=sum(e['event']=='started' and Path(e['request_file']).is_relative_to(RUN) for e in events),usage_by_model=usage,raw_request_events=events,inflight=[],failures=[r for r in rows if r['render_status']!='rendered'],
        control_definitions=p['control_labels'],interpretation=p['ablation_scope'],prior_results_read_only=True,
        bindings={str(f):sha(f) for f in [RUN/'PROTOCOL.json',OUT/'ACTUAL_INPUT_AUDIT.json',OUT/'metrics/RESULTS.json',image_file,prior_file,Path(__file__).resolve()]})
    save(OUT/'COMPARISON.json',report);build_viewer(report)
    subprocess.run([NODE,str(Path(__file__).with_name('check_raw_perception_v1.cjs')),str(OUT)],check=True)
    print('RAW_PERCEPTION_COMPARISON_COMPLETE',flush=True)
    for m in models:print(m['model'],m['comparisons']['full_vs_raw_perception'].get('ssim_gray_fullframe_v1'),flush=True)


def build_viewer(report):
    url=lambda f:quote(os.path.relpath(Path(f).resolve(),OUT),safe='/')
    sources=read(RUN/'SOURCES_FOR_EVALUATION_ONLY.json')
    data=dict(models=report['models'],pages=PAGES,usage=report['usage_by_model'],sources={p:url(sources[p]['receipt']['reference']) for p in PAGES},rows=[])
    for r in report['rows']+report['comparison_rows']:
        if r['arm'] in ['raw_perception','image_only','full','direct_groups']:
            data['rows'].append(dict(model=r['model'],page=r['page'],arm=r['arm'],status=r['render_status'],metrics=r['metrics'],image=url(Path(r['render_folder'])/'render/GeneratedScreen.png') if r.get('render_folder') and r['render_status']=='rendered' else None))
    template=Path(__file__).with_name('raw_perception_twenty_viewer_v1.html').read_text()
    (OUT/'index.html').write_text(template.replace('__DATA__',json.dumps(data,ensure_ascii=False).replace('</','<\\/')))
    save(OUT/'VIEWER_BINDINGS.json',{str(f):sha(f) for f in [OUT/'COMPARISON.json',OUT/'index.html',Path(__file__).resolve()]})


if __name__=='__main__':main()
