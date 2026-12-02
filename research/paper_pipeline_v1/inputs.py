"""Read-only input checks and a separate cohort binding, before any generation."""
import math
from pathlib import Path
from PIL import Image
from viewport_v4.common import save, sha
from viewport_v2.content import box_for
from viewport_v8.source_advance_evidence_v3 import validated_chunk


def check_source(entry, evidence):
    receipt, review, preflight = entry['receipt'], entry['review'], entry['preflight']
    if receipt.get('generated_output_used') is not False or not review.get('source_only'):
        raise ValueError('SOURCE_ONLY_EVIDENCE_REQUIRED')
    if review.get('score_consulted') is not False or review.get('model_output_consulted') is not False:
        raise ValueError('SOURCE_REVIEW_MUST_PRECEDE_GENERATION')
    if receipt['policy'] != 'fixed_resolution_uniform_viewport_v2':
        raise ValueError('VIEWPORT_POLICY_CHANGED')
    assert list(box_for(receipt['native_size'])) == receipt['content_box_xyxy']
    bindings = {}
    for field in ('source','native_content','reference'):
        path = Path(receipt[field]);expected = receipt[field+'_sha256']
        assert sha(path) == expected, 'SOURCE_IMAGE_DRIFT'
        bindings[str(path)] = expected
    assert sha(review['ocr_path']) == review['ocr_sha256'], 'SOURCE_OCR_DRIFT'
    bindings[review['ocr_path']] = review['ocr_sha256']
    assert review['reference_sha256'] == receipt['reference_sha256']
    assert review['native_content_sha256'] == receipt['native_content_sha256']
    with Image.open(receipt['reference']) as im:
        assert list(im.size) == receipt['canvas'] == preflight['canvas']
    assert preflight['valid'] is True
    groups = preflight['groups'];ids = [g['id'] for g in groups]
    assert ids and len(ids) == len(set(ids)), 'DUPLICATE_OR_EMPTY_GROUPS'
    width,height = receipt['canvas']
    for group in groups:
        b=group['box']
        assert len(b)==4 and all(type(v) in (int,float) and math.isfinite(v) for v in b)
        assert 0<=b[0]<b[2]<=width and 0<=b[1]<b[3]<=height, 'GROUP_FRAME_OUTSIDE_CANVAS'
    validated_chunk(entry,groups,evidence)
    return dict(bindings=bindings,group_count=len(groups),canvas=receipt['canvas'],
                source_only=True,source_review_declarations_bound=True)


def bind_cohort(sources, evidence_paths, destination):
    """Consumes reviewed grouping/viewport evidence; does not perform grouping.

    New images must receive their own upstream grouping and source review.
    This only binds inputs; it neither creates nor authorizes an API run.
    """
    from viewport_v4.common import read
    if not sources or set(sources)!=set(evidence_paths):
        raise ValueError('COHORT_AND_EVIDENCE_IDS_MUST_MATCH')
    rows=[];bindings={}
    for page,entry in sources.items():
        assert str(entry['receipt']['page']) == page
        evidence_path=Path(evidence_paths[page]).resolve()
        report=check_source(entry,read(evidence_path))
        bindings.update(report['bindings']);bindings[str(evidence_path)]=sha(evidence_path)
        rows.append(dict(page=page,group_count=report['group_count'],canvas=report['canvas']))
    destination=Path(destination);destination.mkdir(parents=True,exist_ok=False)
    save(destination/'SOURCES.json',sources)
    bindings[str((destination/'SOURCES.json').resolve())]=sha(destination/'SOURCES.json')
    save(destination/'COHORT_BINDING.json',dict(pages=list(sources),rows=rows,bindings=bindings,
        source_advances={k:str(Path(v).resolve()) for k,v in evidence_paths.items()},
        generation_authorized=False,new_api_calls=0,
        note='Source preparation only. Declare development versus held-out status separately before any run.'))
    return destination/'COHORT_BINDING.json'
