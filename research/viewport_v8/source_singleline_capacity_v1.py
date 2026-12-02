"""Necessary source-line capacity evidence before prospective local acceptance.

This is not a font estimator or a replacement layout gate. Exact single-line
bindings can expose an impossible width at the proposed font before rendering.
Historical acceptance/results are never rewritten by this module.
"""
import math
import re
from copy import deepcopy
from .source_context_binding_v1 import bind_tree
from .layout_capacity_v2 import line_count


def prepare(local, evidence):
    tasks, records = [], []
    def walk(n): return [n]+[v for c in n.get('children',[]) for v in walk(c)]
    exact=lambda s: re.sub(r'\s+','',s)
    for group in local['locals']:
        gid=group['group_id'];rows=evidence.get(gid,[]);source={s['source_ocr_id']:s for s in rows}
        bindings,ambiguous=bind_tree(group['root'],rows)
        for node in walk(group['root']):
            if node['kind']!='text':continue
            ident=node['id'];r={'group':gid,'node':ident,'status':'unbound_source'};records.append(r)
            if ident in ambiguous:r['status']='ambiguous_source';continue
            if ident not in bindings:continue
            support=bindings[ident];lines=[source[i] for i in support['source_ocr_ids']]
            if len(lines)!=1 or line_count([s['canonical_box'] for s in lines])!=1:
                r['status']='multiple_source_fragments_not_measured';continue
            src=lines[0]
            if exact(src['text'])!=exact(node['text']):r['status']='nonexact_source_text';continue
            # Explicit authored line breaks have their own layout semantics.
            # Do not pretend the width bound proves how those lines render.
            if '\n' in node['text'] or '\r' in node['text']:
                r['status']='authored_multiline_not_measured';continue
            style=deepcopy(node.get('style',{}))
            if style.get('fontFamily','system') not in ('system','serif','monospace'):
                r['status']='unsupported_font_mapping';continue
            if any(k in style and (type(style[k]) not in (float,int) or not math.isfinite(style[k]))
                   for k in ('fontSize','lineHeight','letterSpacing')):
                r['status']='unsupported_numeric_style';continue
            mid=str(len(tasks))
            tasks.append({'id':mid,'style':style,'lines':[{'text':node['text'],'kind':'authored'},
                                                        {'text':src['text'],'kind':'source'}]})
            r.update(status='measurement_required',measurement_id=mid,text=node['text'],source_text=src['text'],
                     source_ocr_id=src['source_ocr_id'],source_box=src['canonical_box'],proposed_style=style)
    return {'tasks':tasks,'records':records,'changes':[],'new_api_calls':0}


def evaluate(prepared, measured):
    assert measured['network_attempts']==0
    tasks={t['id']:t for t in prepared['tasks']};rows={r['id']:r for r in measured['rows']}
    assert len(tasks)==len(prepared['tasks']) and len(rows)==len(measured['rows']) and rows.keys()==tasks.keys()
    records=deepcopy(prepared['records']);issues=[]
    for record in records:
        if record['status']!='measurement_required':continue
        mid=record['measurement_id'];m=rows[mid];task=tasks[mid]
        assert len(m['lines'])==2
        for got,wanted in zip(m['lines'],task['lines']):
            assert all(got[k]==v for k,v in wanted.items())
            assert type(got['advance']) in (float,int) and math.isfinite(got['advance']) and got['advance']>=0
        # Compare the complete authored string, including its actual spacing.
        advance=m['lines'][0]['advance'];box=record['source_box'];width=box[2]-box[0]
        assert width>0 and math.isfinite(width)
        lower_bound=abs(advance-width)/2
        record.update(status='measured',advance=advance,source_advance=m['lines'][1]['advance'],
                      source_width=width,best_single_line_edge_error=lower_bound,computed=m['computed'],
                      necessary_edge_condition_pass=lower_bound<=12)
        if lower_bound>12:
            issues.append({'code':'SOURCE_SINGLE_LINE_WIDTH_INCOMPATIBLE','group':record['group'],'node':record['node'],
                'source_ocr_id':record['source_ocr_id'],'source_box':box,'proposed_font':record['proposed_style'],
                'computed_font':m['computed'],'authored_advance':advance,'source_width':width,
                'best_possible_horizontal_edge_error':lower_bound,'unchanged_edge_limit':12,
                'assumptions':['Exact source-text binding after whitespace normalization; no punctuation substitution.',
                               'Preserve the source observed single line at the proposed font in the current renderer.'],
                'meaning':'A wider container or translation cannot satisfy both source horizontal edges at this font.',
                'action':'Review source crop, initial typography and semantic allocation together before acceptance. Do not delete, clip, loosen limits or shrink already accepted output.'})
    return {'schema':'source-singleline-capacity-v1','records':records,'issues':issues,
        'necessary_capacity_pass':not issues,'full_layout_pass':None,'changes':[],
        'historical_acceptance_modified':False,'source_font_inferred':False,'new_api_calls':0,
        'limits':'Width is a necessary condition, not a full rendering or source-position verdict. Ambiguous/unbound/multiline text remains unverified, not passed. OCR boxes can be inaccurate.'}
