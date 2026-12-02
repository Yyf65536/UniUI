"""Explicit empty plot surfaces, independently observed from source pixels."""
from copy import deepcopy
import json
import math

from .fullpage_metrics import load_srgb
from .group_checkpoints import digest
from .grouping import sha,pixel_sha
from .io_utils import encode_image,write_json,write_text
from .source_response_boundary import parse_source_object_response

CONTRACT='source_verified_empty_chart_surface_v1'
METADATA_CONTRACT='source_verified_empty_chart_surface_v2'
ROUTING_CONTRACT='source_verified_chart_surface_routing_v3'
KIND_CONTRACT='source_verified_chart_kind_witness_v4'
ROUTING_CONTRACTS=(ROUTING_CONTRACT,KIND_CONTRACT)
SUPPORTED=(CONTRACT,METADATA_CONTRACT,*ROUTING_CONTRACTS)
POLICY=('An explicitly declared empty plot remains a plain DSL surface. A blind '
    'source-only observation must confirm no visible data marks; unclear or '
    'nonempty observations reject. Never convert a requested curve to empty, '
    'invent geometry, delete content, modify source pixels, or accept empty '
    'required chartGeometry. One physical observation per declaration, inside '
    'the shared page chart-leaf capacity; no extra repair or transport retry.')


def validate_config(config):
    contract=config.get('source_empty_chart_surface_contract')
    if contract is None:return None
    if contract not in SUPPORTED:raise ValueError('UNKNOWN_EMPTY_CHART_SURFACE_CONTRACT')
    required={'local_chart_completion_contract':'source_split_charts_v1',
        'local_chart_request_path_contract':'source_chart_request_path_v1',
        'local_coordinate_contract':'declared_source_frame_v1',
        'local_skeleton_schema_contract':'source_shallow_schema_v1',
        'local_response_boundary_contract':'source_json_boundary_v1',
        'source_content_contract':'source_execution_v2'}
    if any(config.get(k)!=v for k,v in required.items()):
        raise ValueError('EMPTY_CHART_SURFACE_REQUIRES_BOUND_DECLARED_SPLIT_SOURCE')
    return contract


def prompt_suffix(contract):
    if contract not in SUPPORTED:raise ValueError('UNKNOWN_EMPTY_CHART_SURFACE_CONTRACT')
    prompt=('\nEXPLICIT EMPTY PLOT SURFACE '+contract+': A plot area with NO visible '
        'data trace or bars is NOT a polyline/vertical_bars request. Retain that '
        'area as a plain container with its visible fill/border geometry and '
        'properties.emptyChartSurface:{state:"empty"}. It has no text, art, '
        'chartRequest or chartGeometry. Keep source labels/axes/other decoration '
        'as separate leaves. Visible curves/bars still require the original '
        'nonempty image chartRequest. The empty declaration receives a separate '
        'blind source observation; uncertainty/data marks reject it. Do NOT '
        'replace a real plot with an empty surface, omit content or guess from '
        'the group name alone. FULL skeletons/repairs only; old PATCH permissions '
        'and all source/bounds/content gates remain.\n')
    if contract in ROUTING_CONTRACTS:
        prompt=prompt.replace('uncertainty/data marks reject it.',
            'uncertainty rejects it. A bound positive source observation of visible '
            'polyline/bars routes only that surface to independent chart geometry; '
            'its box, styles, IDs, order and all sibling content remain frozen.')
        prompt+='Faint or pale repeated visible bars still need source-supported geometry; never erase them by declaring empty.\n'
    if contract==KIND_CONTRACT:
        prompt+=('ALL CHART REQUESTS receive one independent blind source-kind observation before geometry. '
            'The request kind is a hypothesis, not evidence. Use the exact visible DATA region: '
            'axes, gridlines, time labels, backgrounds and clipped slices do not justify bars or a curve. '
            'Do not invent a second volume plot from the price chart time axis. '
            'Keep each complete visible plot and its source baseline together, not adjacent thin horizontal slices. '
            'A positive different kind may correct only that request kind/description. '
            'Empty/other/uncertain actual requests reject before any geometry or geometry repair; '
            'they are never silently erased or converted to a guessed blank background.\n')
    return prompt


def declared_surfaces(children,contract=None):
    if contract is None:return []
    if contract not in SUPPORTED:raise ValueError('UNKNOWN_EMPTY_CHART_SURFACE_CONTRACT')
    ids=[];seen=set()
    for node in children:
        identity=node.get('id');props=node.get('properties',{})
        if not isinstance(identity,str) or not identity or identity in seen:
            raise ValueError('EMPTY_CHART_SURFACE_LEAF_IDS')
        seen.add(identity)
        if not isinstance(props,dict):raise ValueError('EMPTY_CHART_SURFACE_PROPERTIES')
        if 'emptyChartSurface' not in props:continue
        if (props['emptyChartSurface']!={'state':'empty'} or node.get('type')!='container'
                or node.get('children') not in (None,[])
                or any(k in props for k in ('text','textBox','textRuns','textDelegate',
                    'chartRequest','chartGeometry','source','art','svg'))
                or 'chartRequest' in node or 'chartGeometry' in node
                or not isinstance(node.get('style',{}).get('backgroundColor'),str)):
            raise ValueError('EMPTY_CHART_SURFACE_REQUIRES_PLAIN_DECLARED_SURFACE:'+identity)
        ids.append(identity)
    return ids


def observation_surfaces(children,contract):
    """Original requests first, then empty declarations; each consumes one slot."""
    empty=declared_surfaces(children,contract)
    if contract!=KIND_CONTRACT:return empty
    from .source_split_charts import chart_requests
    return chart_requests(children,{'description':''},contract)+empty


def source_binding(children,parent,sample,leaf_id,contract,source_bindings):
    if leaf_id not in observation_surfaces(children,contract):raise ValueError('EMPTY_CHART_SURFACE_NOT_DECLARED')
    canonical,_=load_srgb(sample.screenshot,assume_untagged_srgb=True)
    native,_=load_srgb(sample.native_screenshot or sample.screenshot,assume_untagged_srgb=True)
    node=next(n for n in children if n['id']==leaf_id);s=node['style'];ox,oy=parent['style']['offset']
    x,y=s['offset'];w,h=s['width'],s['height'];box=[ox+x,oy+y,ox+x+w,oy+y+h]
    if (any(isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) for v in (ox,oy,x,y,w,h,*box))
            or w<=0 or h<=0 or not (0<=box[0]<box[2]<=canonical.width and 0<=box[1]<box[3]<=canonical.height)):
        raise ValueError('EMPTY_CHART_SURFACE_SOURCE_REGION_INVALID')
    sx,sy=native.width/canonical.width,native.height/canonical.height
    mapped=[box[0]*sx,box[1]*sy,
        native.width if box[2]==canonical.width else box[2]*sx,
        native.height if box[3]==canonical.height else box[3]*sy]
    cropbox=[math.floor(mapped[0]),math.floor(mapped[1]),math.ceil(mapped[2]),math.ceil(mapped[3])]
    binding={'schema':contract,'source_digest':digest(children),'leaf_id':leaf_id,
        'parent_sha256':digest(parent),'source_bindings':deepcopy(source_bindings),
        'canonical_page_xyxy':box,'native_crop_xyxy':cropbox,
        'canonical_source_pixel_sha256':pixel_sha(sample.screenshot),
        'native_source_sha256':sha(sample.native_screenshot or sample.screenshot),
        'native_pixels_per_canonical_pixel':[sx,sy]}
    if contract==KIND_CONTRACT:
        request=node.get('properties',{}).get('chartRequest')
        binding.update(declared_role='chart_request' if request else 'empty_surface',
            requested_kind=request['kind'] if request else None)
    return binding,native.crop(cropbox)


def observation_prompt(binding):
    # No expected emptiness, model description, DSL/style, or generated image.
    visible={k:binding[k] for k in ('source_digest','leaf_id','canonical_page_xyxy')}
    return ('Inspect only the named clean SOURCE region, using the SOURCE group '
        'for location context. Report visible DATA marks: polyline, vertical_bars, '
        'empty, other, or uncertain. Axes/gridlines/text/background alone are NOT '
        'data marks. Empty means a recognizable plot surface with no data marks; '
        'a crop of text, an icon, an arbitrary background, or a clipped/ambiguous '
        'plot is other/uncertain, NOT empty. Never infer missing data. Return '
        'ONLY a JSON object with exactly source_digest,leaf_id,observed_data; '
        'copy bindings exactly, no geometry or description. Bindings: '
        +json.dumps(visible,ensure_ascii=False))


def normalize_observation(response,contract):
    if contract not in SUPPORTED:raise ValueError('UNKNOWN_EMPTY_CHART_SURFACE_CONTRACT')
    if contract==CONTRACT:return response,None
    keys={'source_digest','leaf_id','observed_data'}
    if (not isinstance(response,dict) or set(response) not in (keys,keys|{'type'})
            or 'type' in response and response['type']!='json_object'):
        raise ValueError('EMPTY_CHART_SURFACE_OBSERVATION_METADATA_SCHEMA')
    normalized=deepcopy(response);removed=[]
    if 'type' in normalized:
        normalized.pop('type');removed=[{'field':'type','value':'json_object'}]
    restored=deepcopy(normalized)
    if removed:restored['type']='json_object'
    if restored!=response:raise ValueError('EMPTY_CHART_SURFACE_OBSERVATION_METADATA_MUTATION')
    return normalized,{'schema':contract,'raw_sha256':digest(response),
        'normalized_sha256':digest(normalized),'removed_metadata':removed,
        'source_digest_leaf_and_observed_data_unchanged':True}


def assess_observation(response,binding):
    contract=binding.get('schema',CONTRACT)
    response,normalization=normalize_observation(response,contract)
    if (not isinstance(response,dict) or set(response)!={'source_digest','leaf_id','observed_data'}
            or response['source_digest']!=binding['source_digest'] or response['leaf_id']!=binding['leaf_id']
            or response['observed_data'] not in ('polyline','vertical_bars','empty','other','uncertain')):
        raise ValueError('EMPTY_CHART_SURFACE_OBSERVATION_SCHEMA')
    state=response['observed_data']
    if contract==KIND_CONTRACT:
        role=binding.get('declared_role');kind=binding.get('requested_kind')
        if (role not in ('chart_request','empty_surface')
                or role=='chart_request' and kind not in ('polyline','vertical_bars')
                or role=='empty_surface' and kind is not None):
            raise ValueError('SOURCE_CHART_KIND_BINDING_ROLE')
        if role=='chart_request' and state not in ('polyline','vertical_bars'):
            raise ValueError('SOURCE_CHART_REQUEST_NOT_SUPPORTED:'+state)
    allowed=('empty','polyline','vertical_bars') if contract in ROUTING_CONTRACTS else ('empty',)
    if state not in allowed:raise ValueError('EMPTY_CHART_SURFACE_SOURCE_NOT_EMPTY:'+state)
    proof={'schema':contract,'leaf_id':binding['leaf_id'],'source_digest':binding['source_digest'],
        'observation_sha256':digest(response),'confirmed_no_visible_data_marks':state=='empty',
        'skeleton_unchanged':True,'limits':'A fallible model source observation, not a pixel oracle or fidelity score.'}
    if contract in ROUTING_CONTRACTS:
        proof.update(observed_data=state,positive_source_route=state!='empty')
    if contract==KIND_CONTRACT:
        proof.update(declared_role=role,requested_kind=kind,
            original_request_requires_positive_source_marks=role=='chart_request')
    if normalization is not None:proof['response_normalization']=normalization
    return proof


def verify(children,parent,sample,leaf_id,client,directory,contract,source_bindings,group_image):
    binding,crop=source_binding(children,parent,sample,leaf_id,contract,source_bindings)
    directory.mkdir(parents=True,exist_ok=False);crop.save(directory/'source-native-region.png')
    binding.update(source_native_crop_sha256=sha(directory/'source-native-region.png'),
        group_image_sha256=sha(group_image))
    write_json(directory/'source-binding.json',binding);write_json(directory/'frozen-skeleton.json',children)
    prompt=observation_prompt(binding);write_text(directory/'prompt.txt',prompt)
    content=[{'text':prompt},{'text':'CLEAN SOURCE REGION'},
        {'image':'data:image/png;base64,'+encode_image(directory/'source-native-region.png')},
        {'text':'CLEAN SOURCE GROUP context'}, {'image':'data:image/png;base64,'+encode_image(group_image)}]
    try:raw=client.complete([{'role':'user','content':content}],json_format=True)
    except Exception as exc:
        write_json(directory/'validation.json',{'accepted':False,'transport_failed':True,
            'error_type':type(exc).__name__,'physical_attempts':1})
        raise
    write_text(directory/'response.txt',raw)
    try:
        parsed,boundary=parse_source_object_response(raw);write_json(directory/'parsed.json',parsed)
        if contract!=CONTRACT:
            normalized,normalization=normalize_observation(parsed,contract)
            write_json(directory/'normalized.json',normalized);write_json(directory/'normalization.json',normalization)
        if (sha(sample.native_screenshot or sample.screenshot)!=binding['native_source_sha256']
                or pixel_sha(sample.screenshot)!=binding['canonical_source_pixel_sha256']
                or sha(group_image)!=binding['group_image_sha256']
                or sha(directory/'source-native-region.png')!=binding['source_native_crop_sha256']):
            raise ValueError('EMPTY_CHART_SURFACE_SOURCE_CHANGED_DURING_OBSERVATION')
        proof=assess_observation(parsed,binding)
    except (ValueError,TypeError,KeyError) as exc:
        write_json(directory/'validation.json',{'accepted':False,'error':str(exc),'physical_attempts':1})
        raise
    write_json(directory/'validation.json',{'accepted':True,'proof':proof,'boundary':boundary,'physical_attempts':1})
    return {'leaf_id':leaf_id,'source_binding':binding,'proof':proof}
