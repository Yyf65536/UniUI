"""Fixed20 integration replay using exact already-rendered artifacts, no calls.

Cache hits require identical shallow/local DSL and compiler bytes. This is an
integration replay, not a fresh render or an independent evaluation sample.
"""
from pathlib import Path
from statistics import fmean
from viewport_v4.common import ROOT, read, save, sha, now
from viewport_v4.compiler import compose
from viewport_v4.contracts import check_local
from viewport_v6.compiler import compile_rn
from .feedback_v6 import replay

OUT = ROOT/'outputs/viewport-v8-repair-ablation-20261105'
N = OUT/'fixed20-within-model-study-18-inputbinding1'
D = OUT/'offline-feedback32'


def run():
    D.mkdir(exist_ok=False)
    frozen = read(N/'FREEZE.json')
    assert all(sha(p) == h for p, h in frozen.items())
    old = read(OUT/'offline-feedback28/RESULTS.json')['rows']
    sources = read(N/'SOURCES.json'); pages = read(N/'PROTOCOL.json')['pages']
    assert [r['page'] for r in old] == pages
    cache = []
    bindings = {str(p): sha(p) for p in [N/'SOURCES.json', N/'PROTOCOL.json', N/'FREEZE.json',
        OUT/'offline-feedback28/RESULTS.json', OUT/'offline-feedback28/metrics/RESULTS.json',
        OUT/'offline-vertical-spacing30/metrics/RESULTS.json',
        OUT/'offline-vertical-spacing30/AUDIT_REPORT.json', Path(__file__),
        ROOT/'research/viewport_v8/feedback_v6.py', ROOT/'research/viewport_v8/feedback_v5.py',
        ROOT/'research/viewport_v8/source_vertical_spacing_v1.py']}
    def add(folder, rendered):
        paths = [folder/'local.json', folder/'shallow.json', folder/'GeneratedScreen.tsx',
                 folder/'STRONG_GATE.json', rendered/'GeneratedScreen.json', rendered/'GeneratedScreen.png']
        for p in paths: bindings[str(p)] = sha(p)
        cap = read(rendered/'GeneratedScreen.json')
        assert cap['typechecked'] and not cap['pageErrors']
        cache.append((folder, rendered, read(folder/'shallow.json'), read(folder/'local.json')))
    for row in old:
        if not row.get('baseline'): continue
        add(Path(row['baseline']), Path(row['baseline'])/'render')
        receipt = OUT/'offline-feedback28'/('page-'+row['page'])/'RESULT.json'
        bindings[str(receipt)] = sha(receipt)
        for step in read(receipt)['steps']:
            if step['changes']: add(Path(step['output']), Path(step['output'])/'render')
    v = OUT/'offline-vertical-spacing30/page-21'
    add(v, v/'evaluation/render')
    save(D/'PROTOCOL.json', {'created': now(), 'pages': pages, 'models': ['glm-5.3-flash'],
        'inputs': bindings, 'new_api_calls': 0, 'new_renders': 0,
        'mode': 'exact-artifact replay of actual previous captures; no score-based choice',
        'six_stage_sequence': ['margin_box', 'wrapping', 'minimum_tracks', 'source_gutters', 'blank_tracks', 'source_vertical_spacing'],
        'not_promoted_to_frozen_run': True, 'first_generation_improvement': 'not established'})
    hits = []
    def emit(folder, shallow, local, entry):
        assert check_local(local, shallow, entry['preflight']['groups'])['valid']
        candidates = [x for x in cache if x[2] == shallow and x[3] == local]
        assert candidates, 'UNMEASURED_COMPOSED_OUTPUT_REQUIRES_REAL_RENDER'
        original, rendered, _, _ = candidates[0]
        code, _ = compile_rn(compose(shallow, local, entry['preflight']))
        assert code == (original/'GeneratedScreen.tsx').read_text(), 'COMPILER_CACHE_MISMATCH'
        folder.mkdir(parents=True, exist_ok=False)
        for name in ('local.json', 'shallow.json', 'GeneratedScreen.tsx', 'STRONG_GATE.json'):
            (folder/name).symlink_to(original/name)
        (folder/'render').symlink_to(rendered, target_is_directory=True)
        hits.append({'output': str(folder), 'original': str(original), 'capture': str(rendered),
                     'code_sha256': sha(original/'GeneratedScreen.tsx'), 'image_sha256': sha(rendered/'GeneratedScreen.png')})
        save(folder/'CACHE_BINDING.json', hits[-1])
    metric28 = read(OUT/'offline-feedback28/metrics/RESULTS.json')['rows']
    metric30 = read(OUT/'offline-vertical-spacing30/metrics/RESULTS.json')['rows']
    # Associate quality by page and exact image bytes, never by ranking.
    metrics = metric28 + metric30
    rows = []
    for row in old:
        page = row['page']
        if not row.get('baseline'):
            rows.append({'page': page, 'status': row['status'], 'metrics': None, 'candidate': None})
            continue
        final, gate = replay(row['baseline'], D/('page-'+page), sources[page], emit=emit)
        image_hash = sha(final/'render/GeneratedScreen.png')
        matches = [m for m in metrics if m['page'] == page and m.get('image_sha256') == image_hash]
        assert matches and all(m['metrics'] == matches[0]['metrics'] for m in matches)
        assert len(matches[0]['metrics']) == 14
        rows.append({'page': page, 'status': 'exact_artifact_replay', 'candidate': str(final),
            'strong_gate_issues': len(gate['issues']), 'image_sha256': image_hash,
            'metrics': matches[0]['metrics'], 'metric_source': matches[0]['render_folder'],
            'visual_acceptance': None, 'first_generation': False})
    assert all(sha(p) == h for p, h in bindings.items())
    assert all(sha(p) == h for p, h in frozen.items())
    good = [r for r in rows if r['metrics'] is not None]
    means = {k: {'n': len(good), 'mean': fmean(r['metrics'][k] for r in good)} for k in good[0]['metrics']}
    result = {'rows': rows, 'metric_means': means, 'fixed20': len(rows) == 20,
        'evaluable': len(good), 'geometry_pass_count': sum(r['strong_gate_issues'] == 0 for r in good),
        'cache_hits': hits, 'frozen_hashes_verified': len(frozen), 'new_api_calls': 0, 'new_renders': 0,
        'not_promoted': True, 'first_generation_effect': 'unverified',
        'limitation': 'Saved GLM integration replay only; other models and fresh generation unverified. Whole-page geometry coverage still below frozen full.'}
    save(D/'RESULTS.json', result)
    print({'fixed20': len(rows), 'evaluable': len(good), 'cache_hits': len(hits),
           'geometry_pass_count': result['geometry_pass_count'], 'means': means})


if __name__ == '__main__': run()
