"""Occurrence-aware source coverage BEFORE adding text, including merged DSL runs.

This is diagnostic/gating only. Never deletes text or uses rendered output. A
word being visible in source does not establish that it is absent from a DSL.
"""
from source_ocr_grounding import locate, normal


def interval_coverage(claims,row,start,end):
    """Union only explicit claims on this OCR row; retain gaps and overlaps."""
    intervals=[]
    for claim in claims:
        occurrence=claim['occurrence']
        if occurrence['row_id']!=row:continue
        lo=max(start,occurrence['normalized_range'][0]);hi=min(end,occurrence['normalized_range'][1])
        if lo<hi:intervals.append((lo,hi,claim))
    edges=sorted({start,end,*[v for lo,hi,_ in intervals for v in (lo,hi)]})
    uncovered=[];overlaps=[]
    for lo,hi in zip(edges,edges[1:]):
        owners=[c for a,b,c in intervals if a<=lo and b>=hi]
        if not owners:uncovered.append([lo,hi])
        if len(owners)>1:overlaps.append({'range':[lo,hi],
            'owners':[{'group':c['group'],'node':c['node']} for c in owners]})
    return {'owners':[c for _,_,c in intervals],'uncovered_ranges':uncovered,
        'overlapping_ranges':overlaps,'has_coverage':bool(intervals)}


def quote_variant(text):
    # Diagnostic equivalence only. Never rewrites content or claims exact OCR
    # character coverage when curly/straight quote glyphs differ.
    return text.translate(str.maketrans({'“':'"','”':'"','‘':"'",'’':"'"}))


def source_coverage(dsl, items, ocr, canvas,*,identity_contract=None):
    claims=[];unlocated=[]
    for group in dsl['children']:
        gs=group['style'];allowed=[*gs['offset'],gs['width'],gs['height']]
        for node in group['children']:
            props=node.get('properties',{});text=props.get('text');s=node['style']
            if not isinstance(text,str) or not text.strip() or props.get('textDelegate'):continue
            item={'text':text,'box':[*s['offset'],s['width'],s['height']],
                  'fontSize':s.get('fontSize',props.get('fontSize',12))}
            occurrence,audit=locate(item,gs['offset'],allowed,ocr,canvas,
                **({'identity_contract':identity_contract,'source_items':items} if identity_contract else {}))
            claim={'group':group['id'],'node':node['id'],'text':text,'literal':normal(text),
                   'allowed':allowed,'occurrence':occurrence}
            if identity_contract:claim['source_identity']=audit['source_identity']
            (claims if occurrence else unlocated).append(claim)
    result=[]
    for item in items:
        occurrence,why=locate(item,[0,0],[0,0,*canvas],ocr,canvas)
        # A unique OCR word anywhere on the page is not proof of this witness's
        # physical occurrence. Keep the old DSL-location tolerance (its geometry
        # may be wrong), but require independent source evidence to be colocated.
        if occurrence:
            a,b=occurrence['source_box'],item['box'];size=item['fontSize']
            if (abs(a[0]+a[2]/2-b[0]-b[2]/2)>max(24,b[2]*.5,2*size)
                or abs(a[1]+a[3]/2-b[1]-b[3]/2)>max(16,2*size)):
                why={'reason':'independent_witness_not_source_colocated','rejected_occurrence':occurrence}
                occurrence=None
        event={'witness':item['id'],'text':item['text'],'source_occurrence':occurrence}
        if not occurrence:
            result.append(dict(event,action='withhold',reason='source_occurrence_not_unique',location_audit=why));continue
        row=occurrence['row_id'];start,end=occurrence['normalized_range']
        coverage=interval_coverage(claims,row,start,end)
        covering=coverage['owners']
        if covering and not coverage['uncovered_ranges']:
            one_full=any(c['occurrence']['normalized_range'][0]<=start and c['occurrence']['normalized_range'][1]>=end for c in covering)
            result.append(dict(event,action='already_declared',
                owners=[{'group':c['group'],'node':c['node'],'text':c['text']} for c in covering],
                reason=('same_source_character_occurrence_covered_by_existing_literal' if one_full else
                    'same_source_character_occurrence_covered_by_span_union'),
                duplicate_ownership=bool(coverage['overlapping_ranges']),
                overlapping_ranges=coverage['overlapping_ranges']));continue
        if coverage['has_coverage']:
            result.append(dict(event,action='withhold',reason='partially_declared_source_phrase',
                owners=[{'group':c['group'],'node':c['node'],'text':c['text']} for c in covering],
                uncovered_ranges=coverage['uncovered_ranges'],overlapping_ranges=coverage['overlapping_ranges'],
                note='Do not append the whole phrase. Uncovered characters still require independent source verification and a unique owner.'));continue
        # If the same literal is contained in an unresolved merged/standalone
        # declaration in a source-compatible group, absence is not established.
        # Hold it for repair; do not append just because the old coordinates fail.
        b=occurrence['source_box'];cx,cy=b[0]+b[2]/2,b[1]+b[3]/2;target=normal(item['text'])
        uncertain=[c for c in unlocated if target in c['literal'] and
            c['allowed'][0]<=cx<=c['allowed'][0]+c['allowed'][2] and
            c['allowed'][1]<=cy<=c['allowed'][1]+c['allowed'][3]]
        if uncertain:
            result.append(dict(event,action='withhold',reason='unresolved_existing_literal_may_cover_source',
                owners=[{'group':c['group'],'node':c['node']} for c in uncertain]));continue
        quote_conflicts=[c for c in unlocated if quote_variant(target)==quote_variant(c['literal'])
            and target!=c['literal'] and c['allowed'][0]<=cx<=c['allowed'][0]+c['allowed'][2]
            and c['allowed'][1]<=cy<=c['allowed'][1]+c['allowed'][3]]
        if quote_conflicts:
            result.append(dict(event,action='withhold',reason='quotation_glyph_variant_existing_declaration',
                owners=[{'group':c['group'],'node':c['node'],'text':c['text']} for c in quote_conflicts],
                note='Literal mismatch remains; not exact coverage and not permission to add another whole sentence.'));continue
        result.append(dict(event,action='missing_candidate',reason='unique_source_occurrence_uncovered',
            note='Not automatic permission to append; blind source crop verification and unique group ownership still required.'))
    return {'schema':'source-occurrence-coverage-v3','events':result,
        'claims':claims,'unlocated_claims':unlocated,
        'policy':'Independent source witness must be spatially colocated even for unique OCR words. Same-row character interval union; merged and split style runs count as existing only where explicitly covered. Partial cover/quote mismatch withhold whole-phrase insertion; keep all uncovered and overlapping intervals. Not global word deletion, content correction, renderer truth or complete human recall. No screenshot/metric feedback. OCR/source transcription are fallible.'}
