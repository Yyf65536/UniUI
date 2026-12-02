"""Reject only newly introduced exact-source single-line wrapping, symmetrically."""
from collections import defaultdict
from copy import deepcopy
from pathlib import Path
import subprocess
from viewport_v4.common import read,save,sha
from viewport_v8.source_layout import norm


def apply(run, model, page, arm, case, candidate, node):
    original = run/model/('raw' if arm=='dsl' else 'direct_initial')/f'page-{page}'
    folder = run/model/('candidate_dsl' if arm=='dsl' else 'candidate_html')/f'page-{page}'
    receipt = folder/'WRAP_GUARD.json'
    if receipt.exists():
        return read(receipt)
    changes=[]
    if candidate['status']=='rendered':
        source=original/'ocr/DOM_SOURCE.json'
        measured=folder/'DOM_WRAP_GUARD.json'
        capture=Path(__file__).with_name('capture_text_v7.cjs')
        if not measured.exists():
            subprocess.run([node,str(capture),str(Path(candidate['folder'])/'index.html'),str(source),str(measured),*map(str,case['entry']['receipt']['canvas'])],check=True,timeout=90)
        found=defaultdict(list)
        for row in read(measured)['rows']:
            found[(row['group'],row['key'])].append(row)
        after=defaultdict(set)
        for (gid,key),rows in found.items():
            if len(rows)==1 and len(rows[0]['lines'])>1:
                after[gid].add(key)
        before={gid:{norm(r['text']) for r in rows if r.get('kind')=='source_single_line_wrapped'}
            for gid,rows in read(original/'CONSTRAINTS.json')['groups'].items()}
        rejected={gid:sorted(keys-before.get(gid,set())) for gid,keys in after.items() if keys-before.get(gid,set())}
        bindings={str(f):sha(f) for f in (source,measured,capture,original/'CONSTRAINTS.json')}
    else:
        rejected={g['id']:['candidate_page_render_failed'] for g in case['entry']['preflight']['groups']}
        bindings={}
    for gid,new_wraps in rejected.items():
        group=run/model/'groups'/page/arm/gid
        final=read(group/'FINAL.json')
        if not (final.get('correction_attempted') and final.get('correction_valid')):
            continue
        archive=group/'MODEL_CORRECTION_ACCEPTED_STRUCTURALLY.json'
        assert not archive.exists()
        save(archive,final)
        first=read(group/'FIRST.json')
        selected=deepcopy(first)
        for key in ('physical_calls','correction_attempted','correction_valid','correction_error'):
            if key in final:selected[key]=final[key]
        selected.update(visual_candidate_retained=False,visual_selection='Retain first accepted output: newly introduced exact-source single-line wrapping.',
            rejected_new_source_line_keys=new_wraps,model_candidate_archive=str(archive),model_candidate_sha256=sha(archive))
        save(group/'FINAL.json',selected)
        changes.append(dict(group=gid,new_source_line_keys=new_wraps,archive=str(archive),archive_sha256=sha(archive)))
    result=dict(changes=changes,bindings=bindings,metric_selection=False,
        rule='One fixed source-constraint check after all model corrections. Keep first accepted group only when a structurally valid candidate introduces a new exact-source single-line wrap (or candidate page cannot render). No styles/text/geometry are repaired; no image score selects the output. Both arms use identical checks. Pre-existing wraps are not removed by this guard.')
    save(receipt,result)
    return result
