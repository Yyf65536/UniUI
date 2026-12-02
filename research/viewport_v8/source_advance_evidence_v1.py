"""Source-only reference text advances for prospective initial generation.

These are browser measurements at fixed reference fonts, not recovered source
font labels, constraints, accepted-output repairs or model-selected candidates.
"""
from pathlib import Path
from viewport_v4.common import ROOT,sha
from viewport_v4.live import ocr_evidence

REFERENCE_STYLES=[{'fontFamily':'system','fontSize':size,'fontWeight':weight}
                  for size in (12,14) for weight in ('400','600')]
RUNTIME_FILES=[ROOT/'research/viewport_v6/compiler.py',
    ROOT/'renderers/expo-runner/node_modules/react-native-web/dist/exports/Text/index.js',
    ROOT/'renderers/expo-runner/node_modules/react-native-web/dist/exports/StyleSheet/compiler/createReactDOMStyle.js']


def source_binding(entry):
    image=Path(entry['receipt']['reference']);ocr=Path(entry['review']['ocr_path'])
    assert sha(image)==entry['receipt']['reference_sha256'],'SOURCE_REFERENCE_DRIFT'
    return {'reference_sha256':sha(image),'ocr_sha256':sha(ocr),
            'runtime_bindings':{str(p):sha(p) for p in RUNTIME_FILES}}


def inputs(entry):
    tasks=[]
    for gid,rows in ocr_evidence(entry).items():
        for row in rows:
            if not row['text'].strip() or '\n' in row['text'] or '\r' in row['text']:continue
            for index,style in enumerate(REFERENCE_STYLES):
                tasks.append({'id':f"{gid}:{row['source_ocr_id']}:{index}",'style':style,
                    'lines':[{'text':row['text'],'source_ocr_id':row['source_ocr_id'],'group':gid,
                              'source_box':row['canonical_box']}]})
    return tasks


def assemble(entry, measurements, browser_version):
    expected=inputs(entry);assert len(expected)==len(measurements),'REFERENCE_MEASUREMENT_COUNT'
    by_id={row['id']:row for row in measurements};assert len(by_id)==len(expected)
    groups={}
    for task in expected:
        m=by_id[task['id']];line=m['lines'][0];source=task['lines'][0]
        assert all(line[k]==v for k,v in source.items()),'SOURCE_TEXT_BINDING_MISMATCH'
        assert len(m['lines'])==1 and line['advance']>0
        group=groups.setdefault(source['group'],{})
        row=group.setdefault(str(source['source_ocr_id']),{'source_ocr_id':source['source_ocr_id'],
            'text':source['text'],'source_box_xyxy':source['source_box'],'reference_advances':[]})
        row['reference_advances'].append({'style':task['style'],'advance_css_px':line['advance']})
    return {'schema':'source-reference-advance-v1','binding':source_binding(entry),
            'browser_version':browser_version,'groups':{g:list(v.values()) for g,v in groups.items()},
            'source_font_size':None,'no_generated_output_input':True,'new_api_calls':0}


def validated_chunk(entry,chunk,evidence):
    assert evidence['schema']=='source-reference-advance-v1'
    assert evidence['binding']==source_binding(entry),'SOURCE_OR_RUNTIME_ADVANCE_DRIFT'
    assert evidence['no_generated_output_input'] is True and evidence['source_font_size'] is None
    original=ocr_evidence(entry);result={}
    for group in chunk:
        gid=group['id'];rows=evidence['groups'].get(gid,[])
        expected=[r for r in original[gid] if r['text'].strip() and '\n' not in r['text'] and '\r' not in r['text']]
        assert len(rows)==len(expected),'SOURCE_ADVANCE_COVERAGE_MISMATCH'
        for row,src in zip(rows,expected):
            assert row['source_ocr_id']==src['source_ocr_id'] and row['text']==src['text']
            assert row['source_box_xyxy']==src['canonical_box']
            assert [r['style'] for r in row['reference_advances']]==REFERENCE_STYLES
            assert all(isinstance(r['advance_css_px'],(int,float)) and 0<r['advance_css_px']<10000 for r in row['reference_advances'])
        result[gid]=rows
    return result
