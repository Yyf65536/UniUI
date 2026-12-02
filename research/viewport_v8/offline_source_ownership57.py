"""Read-only advisory review of saved outputs; no generation or rendering."""
import hashlib
import json
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from viewport_v4.live import ocr_evidence
from .source_text_ownership_v1 import diagnose

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'outputs/viewport-v8-repair-ablation-20261105'
OLD = OUT / 'fixed20-within-model-study-18-inputbinding1'
PROBE = OUT / 'glm-deepseek-unified-probe56-local-recovery1'
DEST = OUT / 'offline-source-text-ownership57'


def read(p):
    return json.loads(Path(p).read_text())


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def put(name, data):
    with (DEST/name).open('x') as f:
        json.dump(data, f, ensure_ascii=False, indent=2, allow_nan=False)


def independent_findings(local, evidence):
    """Separate traversal/count implementation checks the advisory arithmetic."""
    norm = lambda s: ''.join(c for c in unicodedata.normalize('NFKC', s).lower() if c.isalnum())
    by_label = defaultdict(list)
    for group in local['locals']:
        stack = [group['root']]
        while stack:
            node = stack.pop(); stack.extend(node.get('children', []))
            if node.get('kind') == 'text' and isinstance(node.get('text'), str):
                label = norm(node['text'])
                if len(label) >= 4:
                    by_label[label].append((group['group_id'], node['id']))
    result = set()
    for label, copies in by_label.items():
        owners = {g for g, rows in evidence.items() if any(label in norm(r['text']) for r in rows)}
        if len({g for g, _ in copies}) >= 2 and any(g in owners for g, _ in copies):
            result.update((label, g, n) for g, n in copies if g not in owners and owners)
    return result


def run():
    assert not DEST.exists()
    manifests = [OLD/'FREEZE.json', ROOT/'outputs/uniform-viewport20-3model-20261103/UPSTREAM_FREEZE.json',
                 PROBE/'FREEZE.json', PROBE/'CLOSURE_HASHES.json',
                 OUT/'paper-feedback-v6-within-model54/CLOSURE_HASHES.json',
                 OUT/'paper-delivery55/CLOSURE_HASHES.json']
    preserved = {}; manifest_counts = {}
    for manifest in manifests:
        items = read(manifest); items = items.get('bindings', items)
        manifest_counts[str(manifest)] = len(items)
        for path, digest in items.items():
            assert sha(path) == digest, path
            preserved[path] = digest
        preserved[str(manifest)] = sha(manifest)
    audit = read(OLD/'FINAL_WITHIN_MODEL_AUDIT.v1.json')
    sources = read(OLD/'SOURCES.json')
    rows = [dict(cohort='original20', model=r['model'], page=r['page'],
                 folder=r.get('render_folder'), original_status=r['generation_status'])
            for r in audit['rows'] if r['arm'] == 'raw']
    rows += [dict(cohort='probe56', model=r['model'], page=r['page'],
                  folder=str(PROBE/r['model']/('page-'+r['page'])), original_status=r['status'])
             for r in read(PROBE/'PROGRESS.json')['rows']]
    assert len(rows) == 44
    inputs = [Path(__file__), Path(__file__).with_name('source_text_ownership_v1.py'),
              ROOT/'tests/test_source_text_ownership_v1.py', OLD/'SOURCES.json',
              OLD/'FINAL_WITHIN_MODEL_AUDIT.v1.json', PROBE/'PROGRESS.json']
    for row in rows:
        entry = sources[row['page']]
        inputs.append(Path(entry['review']['ocr_path']))
        if row['folder']:
            inputs.append(Path(row['folder'])/'local.json')
    inputs += list((PROBE/'deepseek-v4.1-flash/calls').glob('*p354-local*-v1-*.request.json'))
    bindings = {str(p): sha(p) for p in inputs}
    DEST.mkdir()
    put('INPUT_BINDINGS.json', bindings)
    for row in rows:
        if not row['folder']:
            row.update(status='no_complete_saved_local', diagnostic=None)
            continue
        local = read(Path(row['folder'])/'local.json')
        evidence = ocr_evidence(sources[row['page']])
        result = diagnose(local, evidence)
        expected = independent_findings(local, evidence)
        actual = {(f['normalized_text'], n['group'], n['node']) for f in result['findings']
                  for n in f['output_nodes_outside_source_owner_set']}
        assert expected == actual
        row.update(status='reviewed', diagnostic=result)
    payload_groups = {}
    for request in inputs:
        if request.name.endswith('.request.json'):
            payload = next(t.split('SOURCE_AND_PLAN=', 1)[1] for t in read(request)['prompt'] if 'SOURCE_AND_PLAN=' in t)
            for group in json.loads(payload)['groups']:
                assert group['id'] not in payload_groups
                payload_groups[group['id']] = group['source_ocr']
    assert payload_groups
    footer = [(g, item) for g, items in payload_groups.items() for item in items if str(item['source_ocr_id']) == '35']
    assert len(footer) == 1 and footer[0][0] == 'g07'
    assert all(str(item['source_ocr_id']) != '35' for item in payload_groups['g06'])
    summary = []
    for cohort, model in sorted({(r['cohort'], r['model']) for r in rows}):
        subset = [r for r in rows if (r['cohort'], r['model']) == (cohort, model)]
        summary.append(dict(cohort=cohort, model=model, planned=len(subset),
                            reviewed=sum(r['diagnostic'] is not None for r in subset),
                            unavailable=sum(r['diagnostic'] is None for r in subset),
                            flagged_pages=[r['page'] for r in subset if r['diagnostic'] and r['diagnostic']['findings']],
                            flagged_labels=sum(len(r['diagnostic']['findings']) for r in subset if r['diagnostic'])))
    assert sum(r['status'] == 'reviewed' for r in rows) == 42
    assert all(sha(p) == h for p, h in {**preserved, **bindings}.items())
    put('RESULTS.json', dict(rows=rows, summary=summary))
    put('AUDIT.json', dict(created=datetime.now(timezone.utc).isoformat(),
        planned=44, reviewed=42, unavailable=2, new_api_calls=0, new_renders=0,
        independent_finding_sets_equal=True, source_footer35_actual_request_owner='g07',
        source_footer35_not_in_g06_request=True, manifest_counts=manifest_counts,
        historical_and_input_hashes_unchanged=True, acceptance_or_scores_changed=False,
        limits='Advisory matching against upstream OCR ownership, not a complete semantic or visual correctness test.'))
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == '__main__':
    run()
