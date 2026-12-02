"""Reconstruct canonical DSL from every selected recursive model response."""
import json
from pathlib import Path
from viewport_v4.common import read, save, sha
from paper_pipeline_v1.stage import validate_response
from .method_v15 import enable_typography


def audit(run, output):
    enable_typography()
    protocol = read(run/'PROTOCOL.json')
    assert all(sha(p) == h for p, h in protocol['input_bindings'].items())
    cases = read(protocol['sources'])
    rows, bindings, failed = [], {}, []
    for model in protocol['models']:
        for page in protocol['pages']:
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
                    # Independently traverse the selected nested response. No
                    # style/text/action is edited; only containment is lowered.
                    nodes, ids = [], set()
                    def visit(node, parent):
                        assert node['id'] not in ids and node['id'] != 'root'
                        assert 'parent' not in node
                        ids.add(node['id'])
                        nodes.append(dict({k: v for k, v in node.items() if k != 'children'}, parent=parent))
                        for child in node.get('children', []):
                            visit(child, node['id'])
                    for node in payload['children']:
                        visit(node, 'root')
                    envelope = dict(groups={gid: dict(style=payload['style'], nodes=nodes)})
                    _, proof = validate_response(json.dumps(envelope, ensure_ascii=False), 'local', case['entry'], [group], shallow)
                    assert proof['pipeline_valid']
                    assert proof['canonical'] == result['canonical'], 'CANONICAL_PROJECTION_CHANGED_CONTENT'
                    rows.append(dict(model=model, page=page, group=gid, phase=phase, nodes=len(nodes),
                                     original_model_text=[str(p) for p in originals]))
    assert len(rows) + len(failed) == 576
    save(output, dict(status='passed', accepted_states_verified=len(rows), failed_states=failed,
                      selected_payloads_match_model_text=True, canonical_content_preserved=True,
                      interpretation='Each accepted FIRST/FINAL state is reconstructed from its original model text through the unchanged canonical validator. Failed groups remain failures; this audit does not measure visual quality.',
                      states=rows, bindings={**bindings, str(Path(__file__).resolve()): sha(__file__)}))
    print(dict(status='passed', accepted_states_verified=len(rows), failed_states=len(failed)))


if __name__ == '__main__':
    import sys
    audit(*(Path(p).resolve() for p in sys.argv[1:]))
