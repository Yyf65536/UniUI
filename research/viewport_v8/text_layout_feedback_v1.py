"""Measured line/ancestor explanations for unchanged layout failures.

No font estimator, model call, DSL mutation, acceptance change or nearest-box
matching. OCR line mismatch is advisory; existing gate errors stay decisive.
"""
from copy import deepcopy
from .source_context_binding_v1 import bind_tree
from .layout_capacity_v2 import line_count
from .source_layout import norm
from .correction_context_v1 import build


def diagnose(local, capture, gate, evidence):
    geo={};fragments={}
    for item in capture['diagnostics']['dslGeometry']:
        geo.setdefault(item['id'],[]).append(item)
    for item in capture['diagnostics']['dslTextFragments']:
        fragments.setdefault(item['id'],[]).extend(item['lineBoxes'])
    rows=[]; coverage=[]
    for group in local['locals']:
        gid=group['group_id'];source=evidence.get(gid,[])
        bindings,ambiguous=bind_tree(group['root'],source)
        ocr={x['source_ocr_id']:x for x in source};nodes={};parents={};paths={}
        def visit(node,parent,path):
            assert node['id'] not in nodes,'DUPLICATE_DSL_ID'
            nodes[node['id']]=node;parents[node['id']]=parent;paths[node['id']]=path
            for i,child in enumerate(node.get('children',[])):visit(child,node['id'],path+f'/children/{i}')
        visit(group['root'],None,'/root')
        for node in nodes.values():
            if node['kind']!='text':continue
            ident=node['id'];support=bindings.get(ident)
            row={'group':gid,'node':ident,'canonical_path':paths[ident],'text':node['text'],
                 'requested_style':deepcopy(node.get('style',{})),'source_support':deepcopy(support),
                 'status':'unbound_source','source_observed_lines':None,'rendered_observed_lines':None,
                 'extra_lines':None,'advisories':[],'ancestor_tracks':[]}
            parent=parents[ident]
            while parent is not None:
                ancestor=nodes[parent];items=geo.get(parent,[])
                row['ancestor_tracks'].append({'node':parent,'kind':ancestor['kind'],
                    'layout':ancestor.get('layout'),'requested_style':deepcopy(ancestor.get('style',{})),
                    'rendered':deepcopy(items[0]) if len(items)==1 else None})
                parent=parents[parent]
            if ident in ambiguous:row['status']='ambiguous_source'
            elif support:
                rowsource=[ocr[i] for i in support['source_ocr_ids']]
                row['source_lines']=deepcopy(rowsource)
                # Guard against ancestor union bindings being misused as leaf
                # text support. The binder normalizes punctuation, not geometry.
                assert norm(''.join(x['text'] for x in rowsource))==norm(node['text'])
                row['source_observed_lines']=line_count([x['canonical_box'] for x in rowsource])
                row['status']='source_bound_missing_capture'
                items=geo.get(ident,[]);boxes=fragments.get(ident,[])
                if len(items)==1 and boxes:
                    row.update(status='measured',rendered=deepcopy(items[0]),rendered_line_boxes=deepcopy(boxes),
                               rendered_observed_lines=line_count(boxes))
                    sc,rc=row['source_observed_lines'],row['rendered_observed_lines']
                    if sc is not None and rc is not None:
                        row['extra_lines']=rc-sc
                        if rc>sc:row['advisories'].append('MORE_RENDERED_LINES_THAN_SOURCE')
                    hard_lines=node['text'].splitlines()
                    row['authored_nonempty_lines']=sum(bool(x.strip()) for x in hard_lines)
                    if row['authored_nonempty_lines']>1 and rc is not None and rc>row['authored_nonempty_lines']:
                        row['advisories'].append('EXPLICIT_BREAKS_WITH_ADDITIONAL_AUTOMATIC_WRAP')
                    actual=items[0]['css'];declared=node.get('style',{})
                    same={}
                    for key in ('fontSize','lineHeight'):
                        if key in declared and isinstance(declared[key],(int,float)):
                            value=actual.get(key,'')
                            if isinstance(value,str) and value.endswith('px'):
                                same[key]=abs(float(value[:-2])-declared[key])<.02
                    row['requested_vs_computed_match']=same
            ids={ident,*[a['node'] for a in row['ancestor_tracks']]}
            row['existing_gate_issues']=[deepcopy(i) for i in gate['issues'] if i.get('node') in ids]
            rows.append(row)
        coverage.append({'group':gid,'text_nodes':sum(n['kind']=='text' for n in nodes.values()),
                         'ambiguous_source_nodes':ambiguous})
    return {'text_nodes':rows,'group_coverage':coverage,'gate_issues':deepcopy(gate['issues']),
            'layout_gate_passed':not gate['issues'],'advisories_do_not_change_acceptance':True,
            'changes':[],'new_api_calls':0,'source_matching':'unique normalized text or unique source-column context; never generated coordinates',
            'limits':'OCR lines are observations, not exact font labels; no global infeasibility or universal model/compiler attribution.'}


def correction_request(raw_text, parsed_wire, diagnostic, *, attempts_used):
    """Prepare a bounded correction, never authorize or send a model request.

    Uses the SAME single correction allowance already available for this stage.
    A schema-correct second response with layout failure remains terminal.
    """
    if attempts_used not in (1,2):raise ValueError('ATTEMPT_MUST_BE_ONE_OR_TWO')
    if not diagnostic['gate_issues']:
        return {'status':'no_existing_gate_failure','request':None,'advisories':deepcopy(diagnostic['text_nodes'])}
    if attempts_used==2:
        return {'status':'existing_single_correction_exhausted','request':None,
                'unresolved':deepcopy(diagnostic['gate_issues'])}
    affected={r['node'] for r in diagnostic['text_nodes'] if r['existing_gate_issues'] or r['advisories']}
    context=build(raw_text,parsed_wire,diagnostic['gate_issues'])
    context['measured_layout_evidence']=[deepcopy(r) for r in diagnostic['text_nodes'] if r['node'] in affected]
    context['constraints']=['Keep all source content, controls and source group frames.',
        'Keep accepted text font sizes; do not shrink fonts, clip, delete content or relax bounds.',
        'Correct allocation/spacing using source evidence. Preserve ambiguous evidence as unresolved.',
        'Source line counts are advisory and do not replace the unchanged geometry validator.']
    return {'status':'prepared_within_existing_single_correction','request':context,
            'additional_attempts_allowed':1,'network_authorized_by_this_function':False}
