"""Repair only validator-identified fields, preserving every other source value.

The source is a shallow GROUP-frame leaf list before localization. No clipping,
coordinate guessing, content generation, score input or extra retry is hidden
here. A syntactically valid patch still goes through the original local gates.
"""
from copy import deepcopy
import hashlib
import json
import math
import re

from .chart_geometry import validate_chart
from .inline_text_runs import validate_text_runs
from .local_geometry_edits import canonical_children, containment_residuals

GEOMETRY_CONTRACT = 'per_node_feasible_geometry_v1'


def validate_geometry_config(config):
    contract = config.get('local_component_geometry_contract')
    if contract not in (None, GEOMETRY_CONTRACT):
        raise ValueError('UNKNOWN_COMPONENT_GEOMETRY_CONTRACT')
    if contract and (config.get('local_repair_mode') != 'component_patch_v1'
            or config.get('local_coordinate_contract') != 'declared_source_frame_v1'
            or config.get('local_structure') != 'semantic_leaves_v1'):
        raise ValueError('COMPONENT_GEOMETRY_REQUIRES_DECLARED_COMPONENT_LEAVES')
    return contract


def geometry_feasibility(children, parent, allowed):
    """Conditional mathematical domains, NOT chosen positions or source truth.

    The unchanged local validator tolerates 2px on each edge. Strict interior
    ranges are preferred prompt guidance, not a new gate. Width/height edits
    invalidate the numeric offset domains; final values must be checked jointly.
    Only existing validator-attributed nodes appear; no clipping or solving.
    """
    width, height = parent['style']['width'], parent['style']['height']
    rows = []
    for node in children:
        paths = sorted(p for identity, p in allowed
            if identity == node['id'] and p.startswith('style.'))
        if not paths:
            continue
        style = node['style']; w, h = style['width'], style['height']
        def interval(size, extent, tolerance):
            lo, hi = -tolerance, extent + tolerance - size
            return [lo, hi] if lo <= hi else None
        strict = {'x': interval(w, width, 0), 'y': interval(h, height, 0)}
        tolerated = {'x': interval(w, width, 2), 'y': interval(h, height, 2)}
        rows.append({'node_id': node['id'], 'parent_id': parent['id'],
            'original_group_xywh': [*style['offset'], w, h], 'allowed_paths': paths,
            'offset_if_size_unchanged': {'assumed_width_height': [w, h],
                'preferred_strict_closed_intervals': strict,
                'unchanged_validator_closed_intervals': tolerated},
            'offset_only_feasible_at_validator_tolerance': all(v is not None for v in tolerated.values()),
            'final_coupled_constraints': {'positive_width_height': True,
                'x_min': -2, 'y_min': -2, 'x_plus_width_max': width + 2,
                'y_plus_height_max': height + 2},
            'policy': 'Numeric offset ranges apply ONLY if BOTH dimensions stay unchanged. '
                'If dimensions change, recompute ranges using final dimensions. Choose from source '
                'evidence; no target position is supplied. An empty interval is null, not a clamp.'})
    return {'schema': GEOMETRY_CONTRACT, 'immutable_group_xywh': [0, 0, width, height],
        'validator_tolerance_px': 2, 'preferred_interior_tolerance_px': 0, 'nodes': rows}


def _digest(children):
    return hashlib.sha256(canonical_children(children).encode()).hexdigest()


def chart_issue_details(chart):
    """List independent v1 primitive errors rather than stopping at the first."""
    result={'invalid_polylines':[],'invalid_rectangles':[]}
    if not isinstance(chart,dict) or chart.get('version')!=1:return result
    for key,label in (('polylines','invalid_polylines'),('rects','invalid_rectangles')):
        if not isinstance(chart.get(key),list):continue
        for index,primitive in enumerate(chart[key]):
            probe={'version':1,'polylines':[],'rects':[]};probe[key]=[primitive]
            try:validate_chart(probe)
            except (ValueError,TypeError,KeyError,OverflowError) as exc:
                result[label].append({'index':index,'error':str(exc)})
    return result


def component_repair_spec(children, parent, errors, *, geometry_contract=None):
    """Fail closed when an error cannot be attributed to an existing field."""
    if geometry_contract not in (None, GEOMETRY_CONTRACT):
        raise ValueError('UNKNOWN_COMPONENT_GEOMETRY_CONTRACT')
    digest=_digest(children)
    if any(n.get('children') for n in children):raise ValueError('COMPONENT_REPAIR_SHALLOW_ONLY')
    nodes={n['id']:n for n in children};allowed=set()
    if not errors:raise ValueError('COMPONENT_REPAIR_NO_ERRORS')
    for error in errors:
        if error.startswith('SOURCE_CONTROL_GEOMETRY_CONFLICT:'):
            issue=json.loads(error.split(':',1)[1])
            ids=issue.get('node_ids') if isinstance(issue,dict) else None
            if (not isinstance(issue,dict) or issue.get('schema')!='source_control_occurrence_v1'
                    or issue.get('group')!=parent['id'] or issue.get('kind')!='geometry'
                    or not isinstance(ids,list) or not 1<=len(ids)<=2
                    or any(not isinstance(n,str) or n not in nodes for n in ids)
                    or len(set(ids))!=len(ids)
                    or any(nodes[n].get('type') not in ('button','container','card','text') for n in ids)):
                raise ValueError('COMPONENT_REPAIR_SOURCE_CONTROL_ATTRIBUTION')
            allowed.update((n,'style.'+k) for n in ids for k in ('width','height','offset'))
            continue
        match=re.fullmatch(r'(\d+):CHILD_OUTSIDE_PARENT:.*',error)
        if match:
            index=int(match[1])
            if index>=len(children):raise ValueError('COMPONENT_REPAIR_ERROR_INDEX')
            allowed.update((children[index]['id'],'style.'+k) for k in ('width','height','offset'))
            continue
        found=False
        for prefix,key in (('LOCAL_PROPERTIES_CHART:','chartGeometry'),
                           ('LOCAL_PROPERTIES_TEXT_RUNS:','textRuns'),
                           ('LOCAL_PROPERTIES_TEXT_FLOW:','textFlow')):
            if error.startswith(prefix):
                # IDs themselves may contain colons. Match exact existing IDs.
                hits=[i for i in nodes if error==prefix+i or error.startswith(prefix+i+':')]
                if len(hits)!=1:raise ValueError('COMPONENT_REPAIR_AMBIGUOUS_ERROR_ID')
                if key not in nodes[hits[0]].get('properties',{}):raise ValueError('COMPONENT_REPAIR_MISSING_FIELD')
                allowed.add((hits[0],'properties.'+key));found=True;break
        if not found:raise ValueError('COMPONENT_REPAIR_UNSUPPORTED_ERROR')
    result={'schema':'local-component-edit-v1','source_sha256':digest,
            'allowed_fields':[{'node_id':n,'path':p} for n,p in sorted(allowed)],
            'group_size':[parent['style']['width'],parent['style']['height']],
            'containment_residuals':containment_residuals(children,parent),
            'chart_validation_details':[{'node_id':n,**chart_issue_details(nodes[n]['properties']['chartGeometry'])}
                                        for n,p in sorted(allowed) if p=='properties.chartGeometry'],
            'errors':list(errors)}
    if any(e.startswith('SOURCE_CONTROL_GEOMETRY_CONFLICT:') for e in errors):
        result['source_control_group_origin_canvas_xy']=list(parent['style']['offset'])
    if geometry_contract and any(p.startswith('style.') for _, p in allowed):
        result['geometry_feasibility'] = geometry_feasibility(children, parent, allowed)
    return result


def component_patch_prompt(children, spec):
    return ('''Repair only the listed invalid DSL fields using the ORIGINAL reference and GROUP crop.
Return a JSON object with exactly source_sha256 and edits. Do not return an inventory envelope or rewrite children.
Schema: {"source_sha256":"copy the supplied digest","edits":[{"node_id":"existing ID","path":"one allowed path","before":EXACT_OLD_VALUE,"after":REPAIRED_VALUE}]}.
At most 24 field edits. Copy each before value exactly. Use edits=[] if no evidence-grounded correction is justified.
Every id/path must occur in allowed_fields and may be edited only once. Do not add/delete/reorder nodes, change labels, or alter unlisted fields.
GEOMETRY: style.offset is [x,y] in canonical GROUP pixels, not page/native pixels. All leaves share this group origin. Keep x>=0,y>=0,x+width<=group_width,y+height<=group_height; dimensions positive.
CHART: properties.chartGeometry uses coordinates normalized to its OWN leaf box (0..1), NEVER group pixel numbers. Version1 exact keys: version,polylines,rects. Lines: {points:[[x,y],...],color:"#RRGGBB",width:stroke_pixels}; rectangles: {box:[x,y,w,h],color:"#RRGGBB"}. Each key occurs once. Require 1..180 primitives overall,2..160 points per line,600 points total. Rectangle width and height are strictly positive and the rectangle fits the unit box. Check ALL listed invalid primitives, not only the first error. A zero-volume interval needs no filled rectangle: omit its nondrawing zero-height rectangle, never inflate it to invent activity. Preserve the observed shape, do not replace it with an invented generic chart or empty placeholder.
TEXT: textRuns are exact {text,color} pieces concatenating to the unchanged original text; textFlow is single_line or wrap. No text content can change in this repair stage.
Fix all reported independent problems together. All other source fields are automatically preserved; you do not need to reproduce them. The full local validation runs again after patching, with unchanged bounds.
REPAIR SPEC:\n'''+json.dumps(spec,ensure_ascii=False,separators=(',',':'))+
        ('\nPER-NODE GEOMETRY CHECK: inspect EVERY geometry_feasibility.nodes row, not only the first error. '
         'The numeric intervals are CONDITIONAL on unchanged width AND height. If you edit either dimension, '
         'recompute both intervals from FINAL geometry; never use stale bounds. null means no offset-only solution '
         'at that range. Prefer the strict interior where source-supported; unchanged validator tolerance remains2px. '
         'For each listed node, combine all proposed edits with preserved fields, then verify positive dimensions, '
         'x>=-2,y>=-2,x+width<=group_width+2,y+height<=group_height+2. Source-control conflicts also require '
         'the existing own-label association, not containment alone. Mathematical feasibility does NOT identify '
         'the visually correct position: reread the source crop, preserve meaningful layers, do not blindly place '
         'every node on a boundary or shrink artwork to a dot. No unlisted node or content may change.\n'
         if 'geometry_feasibility' in spec else '')+
        ('\nSOURCE CONTROL: source_box_canvas_xywh is approximate text ink in PAGE pixels, NOT button/background geometry. '
         'Subtract source_control_group_origin_canvas_xy for GROUP offsets. Recheck the clean source to place the existing '
         'control around its own label; never copy glyph boxes as surfaces or invalid detector hints. '
         'Do not rename/delete labels or alter unlisted surfaces.\n'
         if 'source_control_group_origin_canvas_xy' in spec else '')+
        '\nIMMUTABLE GROUP-FRAME SOURCE:\n'+canonical_children(children))


def apply_component_edits(children, response, spec):
    if _digest(children)!=spec['source_sha256']:raise ValueError('COMPONENT_REPAIR_STALE_SPEC')
    if (not isinstance(response,dict) or set(response)!={'source_sha256','edits'} or
            response['source_sha256']!=spec['source_sha256']):
        raise ValueError('COMPONENT_REPAIR_RESPONSE_OR_DIGEST')
    if not isinstance(response['edits'],list) or len(response['edits'])>24:
        raise ValueError('COMPONENT_REPAIR_COUNT')
    allowed={(x['node_id'],x['path']) for x in spec['allowed_fields']}
    original={n['id']:n for n in children};seen=set();pending=[]
    for edit in response['edits']:
        if not isinstance(edit,dict) or set(edit)!={'node_id','path','before','after'}:
            raise ValueError('COMPONENT_REPAIR_EDIT_SCHEMA')
        key=(edit['node_id'],edit['path'])
        if not all(isinstance(x,str) for x in key) or key not in allowed or key in seen:
            raise ValueError('COMPONENT_REPAIR_UNAUTHORIZED_FIELD')
        seen.add(key);section,field=key[1].split('.')
        value=original[key[0]][section][field]
        # JSON equality alone treats true==1. Canonical values remain type-safe.
        encode=lambda x:json.dumps(x,sort_keys=True,ensure_ascii=False,allow_nan=False)
        if encode(edit['before'])!=encode(value):raise ValueError('COMPONENT_REPAIR_BEFORE_MISMATCH')
        after=edit['after']
        if section=='style':
            numbers=after if field=='offset' else [after]
            if (not isinstance(numbers,list) or len(numbers)!=(2 if field=='offset' else 1) or
                any(not isinstance(v,(int,float)) or isinstance(v,bool) or not math.isfinite(v) for v in numbers) or
                field!='offset' and after<=0):raise ValueError('COMPONENT_REPAIR_GEOMETRY')
        elif field=='chartGeometry':validate_chart(after)
        elif field=='textRuns':validate_text_runs(original[key[0]]['properties'].get('text'),after)
        elif field=='textFlow' and after not in ('single_line','wrap'):raise ValueError('COMPONENT_REPAIR_TEXT_FLOW')
        pending.append((key,deepcopy(after)))
    result=deepcopy(children);nodes={n['id']:n for n in result}
    for (identity,path),after in pending:
        section,field=path.split('.');nodes[identity][section][field]=after
    return result,{'schema':'local-component-edit-v1','source_sha256':spec['source_sha256'],
                   'result_sha256':_digest(result),'edited_fields':[{'node_id':k[0],'path':k[1]} for k,_ in pending],
                   'policy':'Only validator-attributed fields changed; all unrelated values and order preserved. No visual accuracy claim.'}
