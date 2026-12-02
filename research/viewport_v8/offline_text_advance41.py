"""Fixed82 saved cells: intrinsic browser advance, no API or screen re-render."""
from pathlib import Path
from collections import Counter,defaultdict
import json,subprocess,re
from viewport_v4.common import ROOT,read,sha,now
from .text_advance_capacity_v1 import classify

OUT=ROOT/'outputs/viewport-v8-repair-ablation-20261105'
OLD=OUT/'fixed20-within-model-study-18-inputbinding1'
PROBE=OUT/'openai-unified-probe37'
D=OUT/'offline-text-advance41'
NODE='$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node'


def save(path,value):
    with path.open('x') as f:json.dump(value,f,ensure_ascii=False,indent=2,allow_nan=False)


def exact(text):
    # Only whitespace; don't hide punctuation/recognition differences.
    return re.sub(r'\s+','',text)


def run():
    D.mkdir(exist_ok=False)
    prior=read(OUT/'offline-text-layout38/RESULTS.json')
    frozen={**read(OLD/'FREEZE.json'),**read(PROBE/'FREEZE.json')}
    assert all(sha(p)==h for p,h in frozen.items())
    sources=read(OLD/'SOURCES.json');ps=read(PROBE/'SOURCES.json')
    impl=ROOT/'research/viewport_v8/measure_text_advance_v1.cjs'
    inputs={str(p):sha(p) for p in [Path(__file__),impl,ROOT/'research/viewport_v8/text_advance_capacity_v1.py',
        OLD/'SOURCES.json',PROBE/'SOURCES.json',OUT/'offline-text-layout38/RESULTS.json',
        ROOT/'research/viewport_v6/compiler.py',
        ROOT/'renderers/expo-runner/node_modules/react-native-web/dist/exports/Text/index.js',
        ROOT/'renderers/expo-runner/node_modules/react-native-web/dist/exports/StyleSheet/compiler/createReactDOMStyle.js']}
    tasks=[];refs=[];cells=[]
    for row in prior['rows']:
        cell={k:row[k] for k in ('model','page','arm','status')};cell['observations']=[];cells.append(cell)
        if row['status']=='unavailable':continue
        diagnostic=Path(row['diagnostic']);inputs[str(diagnostic)]=sha(diagnostic)
        entry=(ps if row['arm']=='probe37_initial' else sources)[row['page']]
        widths={g['id']:g['box'][2]-g['box'][0] for g in entry['preflight']['groups']}
        for t in read(diagnostic)['text_nodes']:
            if t['status']!='measured':continue
            style=t['requested_style'];css=t['rendered']['css'];ident=str(len(tasks))
            assert 'fontSize' in style,'EXPLICIT_FONT_REQUIRED'
            width=float(css['width'].removesuffix('px'))
            content=width-style.get('paddingLeft',0)-style.get('paddingRight',0)-2*style.get('borderWidth',0)
            lines=[{'kind':'source','source_ocr_id':s['source_ocr_id'],'text':s['text'],
                    'source_box':s['canonical_box']} for s in t['source_lines'] if s['text'].strip()]
            lines += [{'kind':'authored','index':i,'text':s} for i,s in enumerate(t['text'].splitlines()) if s.strip()]
            tasks.append({'id':ident,'style':style,'lines':lines})
            observation={'node':t['node'],'group':t['group'],'text':t['text'],
                'source_text_exact':exact(''.join(s['text'] for s in t['source_lines']))==exact(t['text']),
                'content_width':content,'group_width':widths[t['group']],
                'source_lines':t['source_observed_lines'],'render_lines':t['rendered_observed_lines'],
                'extra_lines':t['extra_lines'],'accepted_style':style,'rendered_line_boxes':t['rendered_line_boxes'],
                'requested_vs_computed_match':t['requested_vs_computed_match'],'measurement_id':ident}
            cell['observations'].append(observation);refs.append(observation)
    save(D/'PROTOCOL.json',{'created':now(),'cells':82,'inputs':inputs,'new_api_calls':0,'screen_rerenders':0,
        'scope':'Intrinsic source/authored text advances at unchanged accepted fonts in existing Chromium; source font unknown.',
        'no_style_content_gate_changes':True,'no_source_font_estimation':True,
        'rounding_tolerance_css_px':1,'rounding_does_not_change_acceptance':True,
        'no_cross_model_pooling':True,'no_promote_or_retry':True})
    save(D/'MEASUREMENT_INPUTS.json',tasks)
    completed=subprocess.run([NODE,str(impl),str(D/'MEASUREMENT_INPUTS.json'),str(D/'MEASUREMENTS.json')],
        capture_output=True,text=True,timeout=90,cwd=ROOT)
    (D/'process.txt').write_text(completed.stdout+completed.stderr)
    if completed.returncode:raise RuntimeError('BROWSER_MEASUREMENT_FAILED')
    measured=read(D/'MEASUREMENTS.json');assert len(measured['rows'])==len(refs)
    counts=defaultdict(Counter);parity=[];witnesses=[]
    for observation,measurement in zip(refs,measured['rows']):
        assert measurement['id']==observation['measurement_id']
        observation['computed']=measurement['computed'];observation['line_advances']=measurement['lines']
        for line in measurement['lines']:
            line['classification']=classify(advance=line['advance'],content_width=observation['content_width'],
                group_width=observation['group_width'],source_text_exact=observation['source_text_exact'],
                observed_extra_lines=(observation['extra_lines'] or 0)>0)
        authored=[l for l in measurement['lines'] if l['kind']=='authored']
        if observation['render_lines']==1 and len(authored)==1:
            boxes=observation['rendered_line_boxes']
            captured=max(b[2] for b in boxes)-min(b[0] for b in boxes)
            observation['saved_capture_advance_error']=abs(authored[0]['advance']-captured)
            parity.append({'node':observation['node'],'measurement_id':measurement['id'],
                'error':observation['saved_capture_advance_error']})
    for c in cells:
        key=c['model']+'/'+c['arm'];counts[key]['cells']+=1
        if c['status']=='unavailable':counts[key]['unavailable']+=1
        for o in c['observations']:
            counts[key]['measured_text_nodes']+=1
            for l in o['line_advances']:
                if l['kind']=='source':counts[key][l['classification']]+=1
            if (o['extra_lines'] or 0)>0:
                witnesses.append({k:c[k] for k in ('model','page','arm')}|o)
    assert all(sha(p)==h for p,h in inputs.items()) and all(sha(p)==h for p,h in frozen.items())
    save(D/'RESULTS.json',{'created':now(),'cells':cells,'counts':{k:dict(v) for k,v in counts.items()},
        'wrapped_witnesses':witnesses,'browser_version':measured['browser_version'],
        'network_attempts':measured['network_attempts'],'new_api_calls':0,'screen_rerenders':0,
        'capture_parity':{'n':len(parity),'within_1px':sum(r['error']<=1 for r in parity),
            'max_error':max(r['error'] for r in parity),'rows':parity},
        'historical_bindings_verified':len(frozen),'all_inputs_unchanged':True,
        'limitations':'Matching standalone advances checks runtime mapping on nonwrapped saved texts; not proof of all flex layouts. Source OCR may be wrong, and intrinsic widths do not identify source font. No new success-rate or image-quality result.'})
    print(json.dumps({'measured_nodes':len(refs),'wrapped_nodes':len(witnesses),'parity_n':len(parity),
        'parity_within_1px':sum(r['error']<=1 for r in parity),'max_error':max(r['error'] for r in parity)},indent=2))


if __name__=='__main__':run()
