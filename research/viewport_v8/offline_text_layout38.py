"""Fixed20 raw/full captures plus probe37; no network or new render."""
from pathlib import Path
from collections import Counter,defaultdict
from copy import deepcopy
import json,socket
from viewport_v4.common import ROOT,read,sha,now
from viewport_v4.live import ocr_evidence
from viewport_v3.errors import parse_json
from .text_layout_feedback_v1 import diagnose,correction_request
from .producer_v11 import request,LAYOUT_PREFIX
from .producer_v10 import request as previous_request

OUT=ROOT/'outputs/viewport-v8-repair-ablation-20261105'
OLD=OUT/'fixed20-within-model-study-18-inputbinding1'
PROBE=OUT/'openai-unified-probe37'
D=OUT/'offline-text-layout38'


def save(path,value):
    path.parent.mkdir(exist_ok=True,parents=True)
    with path.open('x') as f:json.dump(value,f,ensure_ascii=False,indent=2,allow_nan=False)


def run():
    D.mkdir(exist_ok=False)
    def deny(*args,**kwargs):raise RuntimeError('OFFLINE_NETWORK_FORBIDDEN')
    socket.create_connection=deny;socket.socket.connect=deny
    frozen={}
    for p in [OLD/'FREEZE.json',PROBE/'FREEZE.json']:
        frozen.update(read(p))
    assert all(sha(p)==h for p,h in frozen.items())
    sources=read(OLD/'SOURCES.json');probe_sources=read(PROBE/'SOURCES.json')
    originals=[r for r in read(OLD/'FINAL_WITHIN_MODEL_AUDIT.v1.json')['rows'] if r['arm'] in ('raw','full')]
    for p,r in read(PROBE/'PROGRESS.json')['pages'].items():
        originals.append({'model':'gpt-5.6-terra','page':p,'arm':'probe37_initial','render_folder':r['render_folder']})
    assert len(originals)==82
    inputs={str(p):sha(p) for p in [Path(__file__),OLD/'SOURCES.json',OLD/'FINAL_WITHIN_MODEL_AUDIT.v1.json',
        PROBE/'SOURCES.json',PROBE/'PROGRESS.json',ROOT/'research/viewport_v8/text_layout_feedback_v1.py',
        ROOT/'research/viewport_v8/producer_v11.py']}
    save(D/'PROTOCOL.json',{'created':now(),'planned_cells':82,'formal_pages':read(OLD/'PROTOCOL.json')['pages'],
        'formal_arms':['raw','full'],'additional_saved_probe_pages':['373','21'],
        'scope':'diagnose every saved text node; construct bounded correction requests only for exact original raw-stage canonical inputs',
        'new_api_calls':0,'new_renders':0,'no_acceptance_changes':True,'no_text_or_style_changes':True,
        'no_fabricated_corrected_outputs':True,'source_line_mismatch_advisory_only':True,'initial_bindings':inputs})
    rows=[];contexts=[];counts=defaultdict(Counter)
    for original in originals:
        model,page,arm=original['model'],original['page'],original['arm'];key=model+'/'+arm
        stats=counts[key];stats['fixed_cells']+=1;folder=original.get('render_folder')
        row={'model':model,'page':page,'arm':arm,'status':'unavailable','diagnostic':None}
        if not folder:rows.append(row);stats['unavailable']+=1;continue
        f=Path(folder);entry=(probe_sources if arm=='probe37_initial' else sources)[page]
        paths=[f/'local.json',f/'STRONG_GATE.json',f/'render/GeneratedScreen.json']
        inputs.update({str(p):sha(p) for p in paths});local,gate,capture=(read(p) for p in paths)
        before=deepcopy((local,gate,capture));d=diagnose(local,capture,gate,ocr_evidence(entry))
        assert before==(local,gate,capture) and d['gate_issues']==gate['issues']
        stats['available']+=1;stats['text_nodes']+=len(d['text_nodes'])
        stats['measured_source_bound_nodes']+=sum(t['status']=='measured' for t in d['text_nodes'])
        stats['extra_line_nodes']+=sum((t['extra_lines'] or 0)>0 for t in d['text_nodes'])
        stats['explicit_and_automatic_wrap_nodes']+=sum('EXPLICIT_BREAKS_WITH_ADDITIONAL_AUTOMATIC_WRAP' in t['advisories'] for t in d['text_nodes'])
        dest=D/model/arm/('page-'+page);save(dest/'DIAGNOSTIC.json',d)
        row.update(status='diagnosed',diagnostic=str(dest/'DIAGNOSTIC.json'));rows.append(row)
        if arm=='full':continue
        parent=PROBE/('page-'+page) if arm=='probe37_initial' else OLD/model/'full'/('page-'+page)
        sh=read(parent/'shallow.json');local_by_id={x['group_id']:x for x in local['locals']}
        for ap in sorted(parent.glob('local-*/ACCEPTED.json')):
            accepted=read(ap);ids=set(accepted['group_ids']);attempt=accepted['attempt']
            assert all(local_by_id[x['group_id']]==x for x in accepted['canonical']['locals']), 'CAPTURE_DOES_NOT_MATCH_STAGE_OUTPUT'
            raw_path=ap.parent/f'v{attempt}.txt';text=raw_path.read_text();wire,errors=parse_json(text,'local');assert not errors
            inputs.update({str(p):sha(p) for p in [ap,raw_path,parent/'shallow.json']})
            scoped=deepcopy(d);scoped['text_nodes']=[r for r in d['text_nodes'] if r['group'] in ids]
            scoped['gate_issues']=[e for e in d['gate_issues'] if e.get('group') in ids or e.get('node','').split('__')[0] in ids]
            context=correction_request(text,wire,scoped,attempts_used=attempt)
            receipt={'model':model,'page':page,'arm':arm,'stage':ap.parent.name,'accepted_attempt':attempt,
                     'status':context['status'],'request_prepared':False,'corrected_output_available':False}
            save(dest/(ap.parent.name+'-CORRECTION_PLAN.json'),context)
            if context['request']:
                chunk=[g for g in entry['preflight']['groups'] if g['id'] in ids]
                sub=dict(sh,groups=[g for g in sh['groups'] if g['id'] in ids])
                images=[('canonical application viewport',Path(entry['receipt']['reference']))]
                images += [(g['id']+' canonical crop',parent/'crops'/(g['id']+'.png')) for g in chunk]
                body,bindings=request(model,'local',entry,chunk,images,sub,repair=context['request'])
                old,old_bindings=previous_request(model,'local',entry,chunk,images,sub,repair=context['request'])
                blocks=[b for i in body['input'] for b in i['content'] if b['type']=='input_text' and LAYOUT_PREFIX in b['text']]
                assert len(blocks)==1 and json.loads(blocks[0]['text'].split(LAYOUT_PREFIX)[1])==context['request']
                normalized=deepcopy(body)
                for item,olditem in zip(normalized['input'],old['input']):
                    for index,b in enumerate(item['content']):
                        if b['type']=='input_text' and LAYOUT_PREFIX in b['text']:item['content'][index]=olditem['content'][index]
                assert normalized==old and bindings==old_bindings,'UNRELATED_REQUEST_CHANGE'
                receipt.update(request_prepared=True,exact_evidence_transported=True,unchanged_schema_and_model_budget=True,
                               image_bindings=bindings,prompt_bytes=len(blocks[0]['text'].encode()))
            contexts.append(receipt)
        print(model,page,arm,'diagnosed; no API calls',flush=True)
    assert all(sha(p)==h for p,h in inputs.items()) and all(sha(p)==h for p,h in frozen.items())
    save(D/'RESULTS.json',{'created':now(),'rows':rows,'contexts':contexts,'summary':{k:dict(v) for k,v in counts.items()},
        'inputs':inputs,'new_api_calls':0,'new_renders':0,'historical_files_unchanged':True,
        'request_counts':dict(Counter(c['status'] for c in contexts)),
        'limits':'Prepared requests were not sent; no corrected outputs, layout improvements or online first-generation gains demonstrated.'})
    print({k:dict(v) for k,v in counts.items()});print(Counter(c['status'] for c in contexts))


if __name__=='__main__':run()
