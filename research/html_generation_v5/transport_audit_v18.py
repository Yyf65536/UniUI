"""Reconstruct canonical DSL from every selected content-frame model response."""
import json
from pathlib import Path
from viewport_v4.common import read, save, sha
from paper_pipeline_v1.stage import validate_response
from .method_v18 import enable_typography
from .method_v9 import normalize


def audit(run, output):
    enable_typography()
    protocol = read(run/'PROTOCOL.json')
    assert all(sha(p) == h for p, h in protocol['input_bindings'].items())
    cases = read(protocol['sources'])
    pages=[p for p in protocol['pages'] if all((run/m/'groups'/p/'dsl'/g['id']/'FINAL.json').exists()
          for m in protocol['models'] for g in cases[p]['entry']['preflight']['groups'])]
    assert set(pages) in (set(read(run/'DEVELOPMENT_PLAN.json')['pilot_pages']),set(protocol['pages']))
    rows, bindings, failed = [], {}, []
    for model in protocol['models']:
        for page in pages:
            case = cases[page]
            for group in case['entry']['preflight']['groups']:
                gid = group['id']; folder = run/model/'groups'/page/'dsl'/gid
                shallow = read(case['shallow'])
                shallow = dict(shallow, groups=[g for g in shallow['groups'] if g['id'] == gid])
                for phase in ('FIRST', 'FINAL'):
                    file = folder/(phase+'.json'); result = read(file)
                    bindings[str(file)] = sha(file)
                    if result['status'] != 'accepted':
                        failed.append(dict(model=model, page=page, group=gid, phase=phase, reason=result.get('reason')))
                        continue
                    payload = result['payload']
                    originals = []
                    for source in (folder/'v1.txt', folder/'v2.txt', folder/'geometry.txt'):
                        if not source.exists():
                            continue
                        try:
                            candidate = json.loads(source.read_text())
                        except json.JSONDecodeError:
                            continue
                        if candidate == payload:
                            originals.append(source)
                    assert originals, 'SELECTED_PAYLOAD_NOT_FROM_MODEL_RESPONSE'
                    for source in originals:
                        bindings[str(source)] = sha(source)
                    # Independently lower the explicit content root; preserve
                    # every model field and the original node sequence.
                    value, _ = normalize(payload, 'dsl')
                    used={n['id'] for n in value['nodes']}
                    ident='content_frame'
                    while ident in used:ident+='_' 
                    content=dict(id=ident,parent='root',kind=value['layout'],role='source content frame',style=value['style'])
                    nodes=[content]+[dict(n,parent=ident if n['parent']=='root' else n['parent']) for n in value['nodes']]
                    envelope=dict(groups={gid:dict(style=dict(alignItems='flex-start',justifyContent='flex-start'),nodes=nodes)})
                    _, proof = validate_response(json.dumps(envelope, ensure_ascii=False), 'local', case['entry'], [group], shallow)
                    assert proof['pipeline_valid']
                    assert proof['canonical'] == result['canonical'], 'CANONICAL_PROJECTION_CHANGED_CONTENT'
                    rows.append(dict(model=model, page=page, group=gid, phase=phase, nodes=len(nodes),
                                     original_model_text=[str(p) for p in originals]))
    assert len(rows)+len(failed)==2*len(protocol['models'])*sum(len(cases[p]['entry']['preflight']['groups']) for p in pages)
    save(output, dict(status='passed', accepted_states_verified=len(rows), failed_states=failed,
                      selected_payloads_match_model_text=True, canonical_content_preserved=True,
                      interpretation='Each accepted FIRST/FINAL state is reconstructed from its original model text through the unchanged canonical validator. Failed groups remain failures; this audit does not measure visual quality.',
                      states=rows, bindings={**bindings, str(Path(__file__).resolve()): sha(__file__)}))
    print(dict(status='passed', accepted_states_verified=len(rows), failed_states=len(failed)))


if __name__ == '__main__':
    import sys
    audit(*(Path(p).resolve() for p in sys.argv[1:]))
