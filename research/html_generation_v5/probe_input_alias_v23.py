"""Zero-API replay: distinguish redundant input aliases from missing real text."""
from pathlib import Path
import json
from viewport_v4.common import ROOT,read,save,sha
from viewport_v3.errors import parse_json
from paper_pipeline_html_v1.compiler import compile_html
from .compiler_native_v2 import compile_rn
from .method_v22 import decode,enable_typography
from .input_alias_v23 import normalize


def main():
    out=ROOT/'outputs/html-v23-input-alias-replay-20261110';out.mkdir(exist_ok=False)
    run=ROOT/'outputs/html20-v22-joint-typography-20261110';p=read(run/'PROTOCOL.json');cases=read(p['sources'])
    enable_typography();rows=[];bindings={str(run/'PROTOCOL.json'):sha(run/'PROTOCOL.json')}
    for model in p['models']:
        for page in ['1492','1963','2818']:
            case=cases[page]
            for group in case['entry']['preflight']['groups']:
                folder=run/model/'groups'/page/'dsl'/group['id'];raw=folder/'v1.txt'
                e=next(json.loads(s) for s in (folder/'requests.jsonl').read_text().splitlines() if json.loads(s)['event']=='started')
                req=read(e['request_file']);schema=next(json.loads(t[t.index('{'):]) for t in req['prompt'] if '"$defs"' in t and 'SHARED_SOURCE_EVIDENCE=' not in t)
                body={'text':{'format':{'schema':schema}}};sh=read(case['shallow']);sh=dict(sh,groups=[g for g in sh['groups'] if g['id']==group['id']])
                original=raw.read_text();before,bv=decode(original,body,case,group,sh,'dsl')
                value,parse_issues=parse_json(original,'alias_replay_v23')
                if parse_issues:value=None
                altered,changes=normalize(value);after,av=decode(json.dumps(altered),body,case,group,sh,'dsl') if changes else (before,bv)
                if before is not None:assert before==after
                if changes:
                    assert after is not None
                    one=dict(case['entry']['preflight'],groups=[group],topology=dict(flow=dict(kind='group',id=group['id'],box=group['box'],core_box=group['core_box']),layers=[]))
                    html,proof,dsl=compile_html(sh,after,one);rn,_=compile_rn(dsl)
                    dest=out/model/page/group['id'];dest.mkdir(parents=True)
                    (dest/'index.html').write_text(html);(dest/'GeneratedScreen.tsx').write_text(rn)
                    save(dest/'CANONICAL.json',after);save(dest/'CHANGES.json',changes)
                rows.append(dict(model=model,page=page,group=group['id'],valid_before=bv['valid'],valid_after=av['valid'],
                    changes=changes,remaining_error_codes=sorted({e.get('code','unknown') for e in av['issues'] if isinstance(e,dict)}),
                    raw_output=str(raw),raw_sha256=sha(raw)))
                bindings[str(raw)]=sha(raw)
    # Conflicts, absent authoritative fields, wrong kinds and unknown styles remain untouched.
    fixtures=[{'nodes':[{'kind':'input','placeholderColor':'#111111','style':{'placeholderColor':'#222222'}}]},
        {'nodes':[{'kind':'input','style':{'placeholderColor':'#111111'}}]},
        {'nodes':[{'kind':'text','placeholderColor':'#111111','style':{'placeholderColor':'#111111'}}]},
        {'nodes':[{'kind':'input','style':{'inventedStyle':1}}]}]
    for v in fixtures:assert normalize(v)==(v,[])
    target=next(r for r in rows if r['model']=='glm-5.3-flash' and r['page']=='1492' and r['group']=='g04')
    assert not target['valid_after'] and 'REQUIRED_FIELD' in target['remaining_error_codes']
    for f in [Path(__file__).resolve(),Path(__file__).with_name('input_alias_v23.py')]:bindings[str(f)]=sha(f)
    save(out/'RESULT.json',dict(status='passed',new_api_calls=0,rows=rows,valid_before=sum(r['valid_before'] for r in rows),
        valid_after=sum(r['valid_after'] for r in rows),conflicting_and_unknown_fields_rejected=True,
        missing_body_text_not_fabricated=True,historical_results_unchanged=True,
        interpretation='Offline transport-contract candidate only. Newly valid replay is not a successfulV22 sample or a predicted visual improvement. Most GLM structural failures remain; this one alias fix alone does not justify a new paid pilot.',bindings=bindings))
    print(dict(status='passed',valid_before=sum(r['valid_before'] for r in rows),valid_after=sum(r['valid_after'] for r in rows),new_api_calls=0))


if __name__=='__main__':main()
