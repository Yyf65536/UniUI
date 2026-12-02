"""Lossless source-coordinate adapter for prospective local-stage requests.

Keep screenshot/source boxes immutable. Root style sizes are local extents,
not global bottom/right coordinates. No output nodes or typography are edited.
"""
from copy import deepcopy


def localize(group):
    result=deepcopy(group);box=result.pop('box');core=result.pop('core_box')
    x,y=box[:2];width,height=box[2]-x,box[3]-y
    assert abs(result.pop('available_width')-width)<1e-8
    assert abs(result.pop('available_height')-height)<1e-8
    to_local=lambda b:[b[0]-x,b[1]-y,b[2]-x,b[3]-y]
    result['canvas_context_only']={'source_rectangle_xyxy':box,'group_origin_xy':[x,y],
        'not_style_sizes':'right/bottom in source_rectangle are page coordinates, never root width/height'}
    result['local_coordinate_system']={'origin':[0,0],'extent_width':width,'extent_height':height,
        'ownership_xyxy':[0,0,width,height],'source_content_core_xyxy':to_local(core),
        'units':'canonical pixels within this group crop'}
    for text in result['source_ocr']:
        b=text.pop('canonical_box');text['local_ink_box_xyxy']=to_local(b)
        text['observed_ink_size_px']={'width':b[2]-b[0],'height':b[3]-b[1]}
        text['typography_note']='Source ink dimensions, not a fixed Text height or exact font-size command. Infer source typography before generation; no post-hoc shrinking to fit.'
    if 'source_palette' in result:
        result['source_palette'].pop('source_box',None)
        result['source_palette']['local_source_box']=[0,0,width,height]
    return result


def verify_roundtrip(original,localized):
    x,y=localized['canvas_context_only']['group_origin_xy']
    to_canvas=lambda b:[b[0]+x,b[1]+y,b[2]+x,b[3]+y]
    assert localized['canvas_context_only']['source_rectangle_xyxy']==original['box']
    assert all(abs(a-b)<1e-8 for a,b in zip(to_canvas(localized['local_coordinate_system']['source_content_core_xyxy']),original['core_box']))
    assert len(original['source_ocr'])==len(localized['source_ocr'])
    for a,b in zip(original['source_ocr'],localized['source_ocr']):
        assert a['text']==b['text'] and a['source_ocr_id']==b['source_ocr_id']
        assert all(abs(i-j)<1e-8 for i,j in zip(a['canonical_box'],to_canvas(b['local_ink_box_xyxy'])))
    return True
