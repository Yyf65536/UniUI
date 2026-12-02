"""Explicit initial-response LTRB representation; not a geometry repair.

Only the first skeleton response uses boxes. All repair routes retain their
existing canonical DSL/patch contracts, budgets and validation thresholds.
"""
from copy import deepcopy
import math

from .group_checkpoints import digest

CONTRACT = 'source_group_ltrb_skeleton_v1'
SPEC = 'dsl_synthesis/source_box_spec.md'
TEMPLATE = 'dsl_synthesis/source_box_skeleton.md'
POLICY = ('Initial GROUP LTRB boxes only; exact subtraction to canonical DSL. '
    'No clamp, rounding, resizing, inferred coordinates or content edits. '
    'All existing source/schema/bounds gates and repair budgets remain authoritative.')


def validate_config(config):
    value = config.get('local_box_skeleton_contract')
    if value is None: return None
    if value != CONTRACT: raise ValueError('UNKNOWN_SOURCE_BOX_SKELETON_CONTRACT')
    required = {'local_coordinate_frame':'group_v2',
        'local_coordinate_contract':'declared_source_frame_v1',
        'local_object_contract':'json_object_v2',
        'local_property_issue_contract':'independent_v1',
        'local_structure':'semantic_leaves_v1',
        'source_content_contract':'source_execution_v2',
        'local_skeleton_schema_contract':'source_shallow_schema_v1',
        'local_response_boundary_contract':'source_json_boundary_v1',
        'local_chart_completion_contract':'source_split_charts_v1'}
    if any(config.get(k) != v for k,v in required.items()):
        raise ValueError('SOURCE_BOX_SKELETON_REQUIRES_DECLARED_UNIQUE_SHALLOW_SOURCE')
    return value


def finite(value):
    return isinstance(value,(int,float)) and not isinstance(value,bool) and math.isfinite(value)


def domains(parent):
    style = parent.get('style',{})
    w,h = style.get('width'),style.get('height')
    if not all(finite(v) and v>0 for v in (w,h)):
        raise ValueError('SOURCE_BOX_PARENT_GEOMETRY')
    return {'preferred_x_edges':[0,w], 'preferred_y_edges':[0,h],
        'existing_tolerance_x_edges':[-2,w+2], 'existing_tolerance_y_edges':[-2,h+2],
        'inequalities':'left < right; top < bottom. All edges in GROUP canonical pixels.',
        'limits':'Domains constrain containment, not source-faithful target boxes. '
            'Do not shrink fonts, crop text or invent frames merely to fit.'}


def unpack(response,parent,source_bindings):
    """Map box geometry only; invalid/outside geometry is never silently fixed."""
    domains(parent)
    if not isinstance(response,dict): raise ValueError('SOURCE_BOX_ENVELOPE')
    allowed = {'coordinate_frame','inventory','children'}
    if set(response) not in (allowed,allowed|{'type'}): raise ValueError('SOURCE_BOX_ENVELOPE')
    if 'type' in response and response['type']!='json_object': raise ValueError('SOURCE_BOX_ENVELOPE_TYPE')
    if response.get('coordinate_frame') != 'group_px': raise ValueError('SOURCE_BOX_GROUP_FRAME_REQUIRED')
    if not isinstance(response.get('children'),list): raise ValueError('SOURCE_BOX_CHILDREN_ARRAY')
    value = deepcopy(response); changes = []; ids = set()
    for index,node in enumerate(value['children']):
        if not isinstance(node,dict): raise ValueError('SOURCE_BOX_LEAF_OBJECT')
        if set(node)-{'id','type','description','box','style','properties','children'}:
            raise ValueError('SOURCE_BOX_LEAF_FIELDS')
        node_id = node.get('id')
        if not isinstance(node_id,str) or not node_id or node_id in ids:
            raise ValueError('SOURCE_BOX_LEAF_IDS')
        ids.add(node_id)
        if node.get('children'): raise ValueError('SOURCE_BOX_SHALLOW_ONLY')
        style = node.get('style')
        if not isinstance(style,dict): raise ValueError('SOURCE_BOX_STYLE_OBJECT')
        if any(k in style for k in ('offset','width','height')):
            raise ValueError('SOURCE_BOX_DUAL_GEOMETRY')
        box = node.get('box')
        if not isinstance(box,list) or len(box)!=4 or not all(finite(v) for v in box):
            raise ValueError('SOURCE_BOX_FINITE_LTRB_REQUIRED')
        left,top,right,bottom = box
        width,height = right-left,bottom-top
        if not all(finite(v) and v>0 for v in (width,height)):
            raise ValueError('SOURCE_BOX_POSITIVE_EXTENT_REQUIRED')
        geometry = {'offset':[left,top],'width':width,'height':height}
        del node['box']; style.update(geometry)
        changes.append({'index':index,'node_id':node_id,'box':deepcopy(box),
                        'canonical_geometry':geometry})
    return value,{'schema':CONTRACT,'raw_sha256':digest(response),
        'canonical_sha256':digest(value),'parent_sha256':digest(parent),
        'source_bindings':deepcopy(source_bindings),'transforms':changes,'policy':POLICY}


def repair_output_prompt():
    return ('\nREPAIR REPRESENTATION OVERRIDE: The compact box contract applied ONLY '
        'to the first skeleton request. For this FULL repair return exactly '
        'coordinate_frame,inventory,children (optional type=json_object only). '
        'Do NOT emit box fields. Every leaf style must contain offset:[x,y], '
        'width and height in the declared group_px/canvas_px frame. Keep all '
        'other existing source, shallow, content and repair permission rules.\n')
