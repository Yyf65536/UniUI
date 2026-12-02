"""Prospective group-local evidence revision; NOT used in development8."""
import json
from .producer_v5 import request as previous
from .group_local_evidence import localize,verify_roundtrip


def request(model,stage,entry,chunk,images,shallow=None,background=None,repair=None):
    body,bindings=previous(model,stage,entry,chunk,images,shallow,background,repair)
    if stage!='local':return body,bindings
    block=body['input'][0]['content'][0]
    prefix,payload=block['text'].split('SOURCE_AND_PLAN=',1);data=json.loads(payload)
    localized=[]
    for original in data['groups']:
        group=localize(original);assert verify_roundtrip(original,group);localized.append(group)
    data['groups']=localized
    data['typed_source_layers']=[{'group':layer['node']['id'],'relation':layer['relation'],'targets':layer['targets']}
                                  for layer in entry['preflight']['topology']['layers']]
    data['coordinate_rule']='All local style dimensions and local_ink_box_xyxy values use group-local canonical pixels. canvas_context_only is source lookup metadata; never copy its right/bottom coordinates as dimensions.'
    block['text']=prefix+'SOURCE_AND_PLAN='+json.dumps(data,ensure_ascii=False)
    body['input'][0]['content'].insert(1,{'type':'input_text','text':
        'LOCAL COORDINATE ADAPTER: each group crop starts at (0,0). Its root may use extent_width and extent_height, '
        'never the canvas bottom/right coordinate. OCR local ink boxes and observed width/height are source typography evidence. '
        'Choose the initial font/line-height to reproduce that source ink, rather than applying generic mobile defaults. '
        'Do not force fixed Text heights, shrink accepted fonts, clip or omit text. '
        'In a non_occluding group, neutral filled rectangles are invalid too: use an icon primitive with color and its source footprint, '
        'and leave all backgroundColor properties absent. The underlying owning group carries the source background. '
        'A horizontal full-width separator beside a full-width content row cannot fit a row parent; represent their source vertical order with a column. '
        'If the root orientation is fixed, use a single column child holding those branches. Preserve both branches and source dimensions.'})
    return body,bindings
