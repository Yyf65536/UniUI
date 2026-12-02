"""Declared canonical coordinate frames for source inventory responses."""
from copy import deepcopy
import math

CONTRACT='declared_source_frame_v1'


def model_evidence(evidence,parent,geometry_contract=None):
    """Expose one local box per observation; retain ownership/text unchanged."""
    from .source_detector_geometry import CONTRACT as GEOMETRY_CONTRACT,abstain_detector_boxes,finite_number
    if geometry_contract not in (None,GEOMETRY_CONTRACT):
        raise ValueError('UNKNOWN_SOURCE_EVIDENCE_GEOMETRY_CONTRACT')
    ox,oy=parent['style']['offset']
    def walk(value):
        if isinstance(value,list):return [walk(v) for v in value]
        if not isinstance(value,dict):return deepcopy(value)
        out={k:walk(v) for k,v in value.items() if k!='canvas_box'}
        if 'canvas_box' in value and 'group_relative_box' not in value:
            box=value['canvas_box']
            out['group_relative_box']=[box[0]-ox,box[1]-oy,box[2]-ox,box[3]-oy]
        return out
    prepared=evidence
    if geometry_contract:
        prepared=deepcopy(evidence)
        for atom in prepared.get('atoms',[]):
            if not isinstance(atom,dict) or 'group_relative_box' in atom:continue
            box=atom.get('canvas_box')
            if not isinstance(box,list) or len(box)!=4 or not all(finite_number(v) for v in box):
                # Do not reinterpret malformed detector page boxes as numbers.
                atom['group_relative_box']=None
    value=walk(prepared)
    value['coordinate_system']='All group_relative_box values are canonical GROUP xyxy. Native detail is reading evidence only.'
    if geometry_contract:value=abstain_detector_boxes(value,parent)
    return value


def source_frame_prompt(prompts,spec,parent,evidence,canvas,template='dsl_synthesis/declared_source_frame.md',geometry_contract=None,schema_contract=None,box_contract=None):
    from .local_prompt_contract import OFFSET_LINE
    from .local_structure import leaf_spec
    from .io_utils import stringify_json
    from .source_shallow_schema import CONTRACT as SHALLOW_CONTRACT,SPEC
    if schema_contract not in (None,SHALLOW_CONTRACT):
        raise ValueError('UNKNOWN_SOURCE_SKELETON_SCHEMA_CONTRACT')
    if schema_contract:
        if template!='dsl_synthesis/declared_source_skeleton.md':
            raise ValueError('SHALLOW_SCHEMA_REQUIRES_SPLIT_SKELETON')
        spec=prompts.load(SPEC)
    else:
        if spec.count(OFFSET_LINE)!=1:raise ValueError('FRAME_SPEC_OFFSET_CONTRACT_CHANGED')
        spec=leaf_spec(spec.replace(OFFSET_LINE,
            '- `offset`: canonical pixel [left,top] in the response coordinate_frame; all leaves use this ONE declared frame.'))
    metadata={'id':parent['id'],'page_origin':parent['style']['offset'],
            'group_size':[parent['style']['width'],parent['style']['height']],'canvas_size':list(canvas.size)}
    if template=='dsl_synthesis/declared_source_skeleton.md':metadata['description']=parent.get('description','')
    if box_contract:
        from .source_box_skeleton import CONTRACT as BOX_CONTRACT,SPEC as BOX_SPEC,TEMPLATE,domains
        if box_contract!=BOX_CONTRACT or not schema_contract:
            raise ValueError('SOURCE_BOX_PROMPT_CONTRACT')
        spec=prompts.load(BOX_SPEC); template=TEMPLATE
        metadata['box_skeleton_contract']=box_contract
        metadata['box_edge_domains']=domains(parent)
    if geometry_contract:metadata['evidence_geometry_contract']=geometry_contract
    if schema_contract:metadata['skeleton_schema_contract']=schema_contract
    prepared=model_evidence(evidence,parent,geometry_contract)
    # The same region payload is appended once in its dedicated source section.
    prepared.pop('source_visible_regions',None)
    prepared.pop('source_chromatic_components',None)
    prompt=prompts.render(template,dsl_spec=spec,
        group_metadata=stringify_json(metadata),
        atomic_components=stringify_json(prepared))
    if evidence.get('source_visible_regions'):
        from .source_region_evidence import source_prompt
        prompt+=source_prompt(evidence['source_visible_regions'])
    if evidence.get('source_chromatic_components'):
        from .source_chromatic_components import source_prompt as chromatic_prompt
        prompt+=chromatic_prompt(evidence['source_chromatic_components'])
    return prompt


def unpack_frame(response,parent):
    """Convert only explicitly declared page pixels; never guess/clamp/resize."""
    if (isinstance(response,dict) and set(response)=={'type','coordinate_frame','inventory','children'}
            and response['type']=='json_object'):
        response=deepcopy(response);del response['type']
    if not isinstance(response,dict) or set(response)!={'coordinate_frame','inventory','children'}:
        raise ValueError('DECLARED_FRAME_ENVELOPE: require coordinate_frame,inventory,children')
    frame=response['coordinate_frame']
    if frame not in ('group_px','canvas_px'):raise ValueError('DECLARED_FRAME_UNKNOWN')
    if not isinstance(response['children'],list):raise ValueError('DECLARED_FRAME_CHILDREN_ARRAY')
    envelope=deepcopy(response);del envelope['coordinate_frame'];changes=[]
    ox,oy=parent['style']['offset']
    for node in envelope['children']:
        if not isinstance(node,dict) or node.get('children'):
            raise ValueError('DECLARED_FRAME_SHALLOW_ONLY')
        if 'offset' in node:
            raise ValueError('DECLARED_FRAME_OFFSET_MUST_BE_IN_STYLE')
        style=node.get('style',{})
        if not isinstance(style,dict):raise ValueError('DECLARED_FRAME_STYLE_OBJECT')
        offset=style.get('offset')
        if (not isinstance(offset,list) or len(offset)!=2 or any(
            not isinstance(v,(int,float)) or isinstance(v,bool) or not math.isfinite(v) for v in offset)):
            raise ValueError('DECLARED_FRAME_EXPLICIT_OFFSET')
        if frame=='canvas_px':
            after=[offset[0]-ox,offset[1]-oy]
            if not all(math.isfinite(v) for v in after):raise ValueError('DECLARED_FRAME_NONFINITE')
            style['offset']=after;changes.append({'node_id':node.get('id'),'before':offset,'after':after})
    return envelope,{'schema':CONTRACT,'declared_frame':frame,'canonical_frame':'group_px',
        'group_page_origin':[ox,oy],'transforms':changes,'policy':'Explicit frame only; dimensions, content, order, artwork and chart unit coordinates unchanged.'}
