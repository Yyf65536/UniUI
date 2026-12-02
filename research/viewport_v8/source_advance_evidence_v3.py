"""Source-only width brackets at a fixed, broader initial typography grid.

Brackets are measured width hypotheses, not labels for the source font. No
generated output, score, accepted typography or retry history is used.
"""
from copy import deepcopy
import math
from viewport_v4.live import ocr_evidence
from .source_advance_evidence_v1 import source_binding

SIZES=(6,7,8,9,10,11,12,13,14,15,16,18,20,22,24,28,32)
WEIGHTS=('400','600')
STYLES=[{'fontFamily':'system','fontSize':size,'fontWeight':weight} for size in SIZES for weight in WEIGHTS]


def inputs(entry):
    tasks=[]
    for gid,rows in ocr_evidence(entry).items():
        for row in rows:
            if not row['text'].strip() or '\n' in row['text'] or '\r' in row['text']:continue
            for index,style in enumerate(STYLES):
                tasks.append({'id':f"{gid}:{row['source_ocr_id']}:{index}",'style':style,
                    'lines':[{'text':row['text'],'source_ocr_id':row['source_ocr_id'],'group':gid,'source_box':row['canonical_box']}]})
    return tasks


def width_bracket(width,measurements):
    assert type(width) in (int,float) and math.isfinite(width) and width>0
    assert len(measurements)==len(SIZES)
    assert [s for s,a in measurements]==list(SIZES)
    assert all(type(a) in (int,float) and math.isfinite(a) and a>0 for s,a in measurements)
    assert all(a<=b for (_,a),(_,b) in zip(measurements,measurements[1:])), 'NONMONOTONIC_WIDTH_GRID'
    lower=[p for p in measurements if p[1]<=width]
    upper=[p for p in measurements if p[1]>=width]
    return {'lower':list(lower[-1]) if lower else None,'upper':list(upper[0]) if upper else None,
            'status':'bracketed' if lower and upper else 'below_measured_range' if not lower else 'above_measured_range'}


def assemble(entry,measurements,browser_version):
    expected=inputs(entry);by_id={r['id']:r for r in measurements}
    assert len(expected)==len(measurements)==len(by_id)
    groups={}
    for task in expected:
        m=by_id[task['id']];assert len(m['lines'])==1
        line=m['lines'][0];source=task['lines'][0]
        assert all(line[k]==v for k,v in source.items())
        assert type(line['advance']) in (int,float) and math.isfinite(line['advance']) and line['advance']>0
        row=groups.setdefault(source['group'],{}).setdefault(str(source['source_ocr_id']),{
            'source_ocr_id':source['source_ocr_id'],'text':source['text'],'source_box_xyxy':source['source_box'],
            'reference_advances':[]})
        row['reference_advances'].append({'style':task['style'],'advance_css_px':line['advance']})
    for group in groups.values():
        for row in group.values():
            width=row['source_box_xyxy'][2]-row['source_box_xyxy'][0]
            row['width_brackets']={weight:width_bracket(width,[(a['style']['fontSize'],a['advance_css_px'])
                for a in row['reference_advances'] if a['style']['fontWeight']==weight]) for weight in WEIGHTS}
    return {'schema':'source-reference-width-brackets-v3','binding':source_binding(entry),
            'sizes':list(SIZES),'weights':list(WEIGHTS),'browser_version':browser_version,
            'groups':{g:list(v.values()) for g,v in groups.items()},'source_font_size':None,
            'source_font_family':None,'no_generated_output_input':True,'new_api_calls':0}


def validated_chunk(entry,chunk,evidence):
    assert evidence['schema']=='source-reference-width-brackets-v3'
    assert evidence['binding']==source_binding(entry)
    assert evidence['sizes']==list(SIZES) and evidence['weights']==list(WEIGHTS)
    assert evidence['source_font_size'] is None and evidence['source_font_family'] is None and evidence['no_generated_output_input'] is True
    original=ocr_evidence(entry);result={}
    for group in chunk:
        gid=group['id'];rows=evidence['groups'].get(gid,[])
        expected=[r for r in original[gid] if r['text'].strip() and '\n' not in r['text'] and '\r' not in r['text']]
        assert len(rows)==len(expected)
        for row,source in zip(rows,expected):
            assert row['source_ocr_id']==source['source_ocr_id'] and row['text']==source['text'] and row['source_box_xyxy']==source['canonical_box']
            assert [r['style'] for r in row['reference_advances']]==STYLES
            for weight in WEIGHTS:
                calculated=width_bracket(source['canonical_box'][2]-source['canonical_box'][0],
                    [(r['style']['fontSize'],r['advance_css_px']) for r in row['reference_advances'] if r['style']['fontWeight']==weight])
                assert calculated==row['width_brackets'][weight]
        result[gid]=deepcopy(rows)
    return result


def compact(evidence,plan):
    groups={g['id']:g for g in plan['groups']};assert set(groups)==set(evidence)
    result={}
    for gid,rows in evidence.items():
        source={r['source_ocr_id']:r for r in groups[gid]['source_ocr']}
        result[gid]=[]
        for row in rows:
            original=source[row['source_ocr_id']]
            assert original['text']==row['text']
            assert original['observed_ink_size_px']['width']==row['source_box_xyxy'][2]-row['source_box_xyxy'][0]
            result[gid].append([row['source_ocr_id'],[
                [row['width_brackets'][w]['lower'],row['width_brackets'][w]['upper'],row['width_brackets'][w]['status']]
                for w in WEIGHTS]])
    return {'family':'system','weights':list(WEIGHTS),'measured_sizes':list(SIZES),
            'row_format':['source_ocr_id','per_weight_[lower_size_and_width,upper_size_and_width,status]'],
            'source_lookup':'same group SOURCE_AND_PLAN.source_ocr text/local_ink_box_xyxy/observed_ink_size_px',
            'source_font_unknown':True,'not_a_required_font_range':True,'groups':result}
