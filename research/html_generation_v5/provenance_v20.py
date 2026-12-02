"""Audit preserved model surface/text styles, budgets and generation provenance."""
from copy import deepcopy
from pathlib import Path
import json
from viewport_v4.common import read,save,sha
from paper_pipeline_v1.stage import validate_response
from .method_v20 import enable_typography
from .method_v9 import normalize
from .surface_contract_v20 import NUMERIC_ADDITIONS,COLOR_ADDITIONS

def nodes(value):
    if isinstance(value,list):
        for v in value:yield from nodes(v)
    elif isinstance(value,dict):
        if "kind" in value and "id" in value:yield value
        for v in value.values():yield from nodes(v)


def audit(run,summary,output):
    enable_typography();protocol=read(run/'PROTOCOL.json');plan=read(run/'DEVELOPMENT_PLAN.json')
    report=read(summary);cases=read(protocol['sources']);pages=plan['pilot_pages']
    assert all(sha(p)==h for p,h in protocol['input_bindings'].items())
    assert report['protocol_sha256']==sha(run/'PROTOCOL.json')
    assert len(report['rows'])==len(pages)*len(protocol['models'])*5
    rows=[];bindings={};failures=[]
    for model in protocol['models']:
        for page in pages:
            case=cases[page]
            for g in case['entry']['preflight']['groups']:
                gid=g['id'];sh=read(case['shallow']);sh=dict(sh,groups=[x for x in sh['groups'] if x['id']==gid])
                for arm in ('dsl','html'):
                    folder=run/model/'groups'/page/arm/gid;log=folder/'requests.jsonl'
                    events=[json.loads(s) for s in log.read_text().splitlines()] if log.exists() else []
                    starts=[e for e in events if e['event']=='started'];closed={e['request_id'] for e in events if e['event'] in ('failed','completed')}
                    assert len(starts)<=6 and all(e['request_id'] in closed for e in starts)
                    stages={e['stage'] for e in starts};assert len(stages)<=2
                    for stage in stages:
                        ss=[e for e in starts if e['stage']==stage];assert len(ss)<=3 and len({e['body_sha256'] for e in ss})==1
                    for phase in ('FIRST','FINAL'):
                        f=folder/(phase+'.json');v=read(f);bindings[str(f)]=sha(f)
                        if v['status']!='accepted':
                            failures.append(dict(model=model,page=page,group=gid,arm=arm,phase=phase,reason=v.get('reason')));continue
                        originals=[]
                        for name in ('v1.txt','v2.txt','geometry.txt'):
                            source=folder/name
                            if not source.exists():continue
                            try:parsed=json.loads(source.read_text())
                            except json.JSONDecodeError:continue
                            if parsed==v['payload']:originals.append(source)
                        assert originals,'PAYLOAD_NOT_ORIGINAL_MODEL_OUTPUT'
                        bindings.update({str(f):sha(f) for f in originals})
                        paragraphs=0
                        if arm=='dsl':
                            payload,_=normalize(v['payload'],'dsl')
                            _,proof=validate_response(json.dumps(dict(groups={gid:payload})),'local',case['entry'],[g],sh)
                            assert proof['pipeline_valid'],proof['issues']
                            expected=proof['canonical']
                            assert expected==v['canonical'],'CANONICAL_GENERATED_STYLE_CHANGED'
                            paragraphs=sum(bool(set(n.get('style',{}))&(NUMERIC_ADDITIONS|COLOR_ADDITIONS)) or (n['kind']=='text' and n['style']['lineHeight']<n['style']['fontSize']) for n in nodes(expected))
                        rows.append(dict(model=model,page=page,group=gid,arm=arm,phase=phase,new_style_nodes=paragraphs,physical_calls=len(starts),logical_slots=len(stages)))
    for row in report['rows']:
        assert sha(row['result_file'])==row['result_sha256']
        if row['render_status']=='rendered':
            assert len(row['metrics'])==14
            assert sha(Path(row['render_folder'])/'render/GeneratedScreen.png')==row['image_sha256']
            assert abs(row['metrics']['ssim_gray_fullframe_v1']-row['previous_ssim'])<1e-12
        else:assert not row['metrics']
    bindings.update({str(p):sha(p) for p in [Path(__file__).resolve(),summary,run/'PROTOCOL.json',run/'DEVELOPMENT_PLAN.json']})
    save(output,dict(status='passed',groups=rows,failed_states=failures,all_selected_payloads_are_model_outputs=True,
        exact_model_text_and_styles_preserved=True,two_logical_slots_three_transient_attempts_verified=True,
        model_comparison_scope='Fixed3 development pilot; no held-out claim or page/model winner mixing.',bindings=bindings))
    print(dict(status='passed',accepted_states=len(rows),failed_states=len(failures)))


if __name__=='__main__':
    import sys
    audit(*(Path(x).resolve() for x in sys.argv[1:]))
