"""Losslessly reference existing source rows instead of repeating their fields."""
from copy import deepcopy
import json
from .producer_v12 import request as previous, PREFIX as OLD_PREFIX, GUIDE
from .source_advance_evidence_v1 import REFERENCE_STYLES

PREFIX='SOURCE_REFERENCE_ADVANCE_TABLE='


def expand(table,plan):
    assert table['settings']==REFERENCE_STYLES,'REFERENCE_STYLE_ORDER_CHANGED'
    groups={g['id']:g for g in plan['groups']}
    assert len(groups)==len(plan['groups']) and set(table['groups'])==set(groups)
    result={}
    for gid,rows in table['groups'].items():
        original=groups[gid]['source_ocr'];source={r['source_ocr_id']:r for r in original}
        assert len(source)==len(original),'DUPLICATE_SOURCE_ID'
        assert len({row[0] for row in rows})==len(rows),'DUPLICATE_REFERENCE_ID'
        output=[]
        for ident,advances in rows:
            assert ident in source and len(advances)==len(REFERENCE_STYLES),'REFERENCE_SOURCE_MISSING'
            row=source[ident]
            output.append({'source_ocr_id':ident,'text':row['text'],
                'source_box_local_xyxy':row['local_ink_box_xyxy'],
                'source_line_width_css_px':row['observed_ink_size_px']['width'],
                'reference_advances':[{'style':style,'advance_css_px':value} for style,value in zip(REFERENCE_STYLES,advances)]})
        result[gid]=output
    return result


def compact(evidence,plan):
    table={'settings':REFERENCE_STYLES,'row_format':['source_ocr_id','advance_css_px_in_settings_order'],
        'source_lookup':'same group SOURCE_AND_PLAN.source_ocr; text, local_ink_box_xyxy and observed_ink_size_px unchanged',
        'groups':{gid:[[r['source_ocr_id'],[a['advance_css_px'] for a in r['reference_advances']]] for r in rows]
            for gid,rows in evidence.items()}}
    assert expand(table,plan)==evidence,'LOSSY_SOURCE_REFERENCE_COMPRESSION'
    return table


def request(model,stage,entry,chunk,images,shallow=None,background=None,repair=None,*,source_advances=None):
    body,bindings=previous(model,stage,entry,chunk,images,shallow,background,repair,source_advances=source_advances)
    if stage!='local' or repair is not None:return body,bindings
    result=deepcopy(body);content=result['input'][0]['content']
    plan=json.loads(content[0]['text'].split('SOURCE_AND_PLAN=',1)[1])
    blocks=[b for b in content if b['type']=='input_text' and OLD_PREFIX in b['text']]
    assert len(blocks)==1
    evidence=json.loads(blocks[0]['text'].split(OLD_PREFIX,1)[1])
    table=compact(evidence,plan)
    blocks[0]['text']=GUIDE+PREFIX+json.dumps(table,ensure_ascii=False,separators=(',',':'),allow_nan=False)
    return result,bindings
