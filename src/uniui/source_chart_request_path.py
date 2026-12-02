"""Explicit known-field placement, not chart or layout inference."""
from copy import deepcopy

from .group_checkpoints import digest

CONTRACT = 'source_chart_request_path_v1'
POLICY = ('Only an unambiguous image leaf root chartRequest may move to '
    'properties.chartRequest. All other fields are unchanged. Every declared '
    'request must complete the original source-bound geometry and merge gates '
    'before code generation. No new request, inferred shape, retry or bounds relaxation.')


def validate_config(config):
    contract = config.get('local_chart_request_path_contract')
    if contract is None: return None
    if contract != CONTRACT: raise ValueError('UNKNOWN_CHART_REQUEST_PATH_CONTRACT')
    required = {'local_chart_completion_contract':'source_split_charts_v1',
        'local_coordinate_contract':'declared_source_frame_v1',
        'local_response_boundary_contract':'source_json_boundary_v1',
        'local_skeleton_schema_contract':'source_shallow_schema_v1',
        'source_content_contract':'source_execution_v2'}
    if any(config.get(k) != v for k,v in required.items()):
        raise ValueError('CHART_REQUEST_PATH_REQUIRES_BOUND_DECLARED_SPLIT_SOURCE')
    return contract


def prompt_suffix(contract):
    if contract != CONTRACT: raise ValueError('UNKNOWN_CHART_REQUEST_PATH_CONTRACT')
    return ('\nEXPLICIT CHART REQUEST PATH CONTRACT '+CONTRACT+': All source chart '
        'requests belong ONLY in image properties.chartRequest:{kind:"polyline" '
        'or "vertical_bars",description:"nonempty source shape description"}. '
        'Never declare chartRequest at leaf root or in both locations. A single '
        'unambiguous root declaration may be relocated by the documented parser; '
        'nothing else is changed. Retain EVERY original source chart request in '
        'canonical FULL repair responses. Geometry patches use their original '
        'response contract and cannot add/delete chart requests. Chart geometry '
        'is generated independently after all source and bounds gates pass.\n')


def normalize(response, parent, source_bindings, contract=None):
    if contract is None: return response, None
    if contract != CONTRACT: raise ValueError('UNKNOWN_CHART_REQUEST_PATH_CONTRACT')
    if not isinstance(response,dict) or not isinstance(response.get('children'),list):
        raise ValueError('CHART_REQUEST_PATH_ENVELOPE')
    value=deepcopy(response);changes=[];requested=[];ids=set()
    for index,node in enumerate(value['children']):
        if not isinstance(node,dict): raise ValueError('CHART_REQUEST_PATH_LEAF')
        node_id=node.get('id')
        if not isinstance(node_id,str) or not node_id or node_id in ids:
            raise ValueError('CHART_REQUEST_PATH_LEAF_IDS')
        ids.add(node_id);props=node.get('properties',{})
        if not isinstance(props,dict): raise ValueError('CHART_REQUEST_PATH_PROPERTIES')
        root='chartRequest' in node;canonical='chartRequest' in props
        if root and ('properties' not in node or canonical):
            raise ValueError('CHART_REQUEST_PATH_AMBIGUOUS_DESTINATION')
        if not root and not canonical: continue
        request=node['chartRequest'] if root else props['chartRequest']
        if (node.get('type')!='image' or not isinstance(request,dict)
                or set(request)!={'kind','description'}
                or request['kind'] not in ('polyline','vertical_bars')
                or not isinstance(request['description'],str) or not request['description'].strip()):
            raise ValueError('CHART_REQUEST_PATH_REQUEST_SCHEMA')
        requested.append(node_id)
        if root:
            props['chartRequest']=node.pop('chartRequest')
            changes.append({'index':index,'node_id':node_id,'from':'chartRequest',
                'to':'properties.chartRequest','request_sha256':digest(request)})
    restored=deepcopy(value)
    for change in changes:
        node=restored['children'][change['index']]
        node['chartRequest']=node['properties'].pop('chartRequest')
    if restored != response: raise ValueError('CHART_REQUEST_PATH_UNAUTHORIZED_MUTATION')
    return value,{'schema':CONTRACT,'raw_sha256':digest(response),
        'normalized_sha256':digest(value),'parent_sha256':digest(parent),
        'source_bindings':deepcopy(source_bindings),'changes':changes,
        'requested_leaves':requested,'all_other_fields_preserved':True,'policy':POLICY}


def consumption_proof(before, after, completion, parent, source_bindings):
    from .source_split_charts import chart_requests, apply_chart_completion
    empty_contract=completion.get('empty_surface_contract')
    requested=chart_requests(before,parent,empty_contract)
    replay=deepcopy(before);routing=None
    if empty_contract:
        from .source_empty_chart_surface import declared_surfaces,ROUTING_CONTRACTS
        empty=declared_surfaces(before,empty_contract)
        if completion.get('empty_surfaces')!=empty:
            raise ValueError('EMPTY_CHART_SURFACE_CONSUMPTION_BINDING')
        if empty_contract in ROUTING_CONTRACTS:
            from .source_chart_surface_routing import route_surfaces
            replay,routing=route_surfaces(before,completion.get('empty_surface_records',[]),parent,source_bindings,empty_contract)
            if (completion.get('surface_routing')!=routing
                    or completion.get('capacity_leaf_ids')!=requested+empty):
                raise ValueError('SOURCE_SURFACE_ROUTE_CONSUMPTION_BINDING')
            requested=chart_requests(replay,parent,empty_contract)
        if routing is None and ([r.get('leaf_id') for r in completion.get('empty_surface_records',[])]!=empty
                or any(r.get('proof',{}).get('confirmed_no_visible_data_marks') is not True
                    for r in completion.get('empty_surface_records',[]))):
            raise ValueError('EMPTY_CHART_SURFACE_CONSUMPTION_BINDING')
    if (completion.get('requested_leaves')!=requested
            or completion.get('initial_skeleton_sha256')!=digest(before)
            or completion.get('completed_skeleton_sha256')!=digest(after)
            or [r.get('leaf_id') for r in completion.get('records',[])]!=requested):
        raise ValueError('CHART_REQUEST_PATH_CONSUMPTION_BINDING')
    for leaf_id in requested:
        target=next((n for n in after if n.get('id')==leaf_id),None)
        if target is None or 'chartGeometry' not in target.get('properties',{}):
            raise ValueError('CHART_REQUEST_PATH_UNCONSUMED')
        replay,_=apply_chart_completion(replay,{'source_digest':digest(replay),
            'leaf_id':leaf_id,'chartGeometry':target['properties']['chartGeometry']},leaf_id)
    if replay!=after or any('chartRequest' in n or 'chartRequest' in n.get('properties',{}) for n in after):
        raise ValueError('CHART_REQUEST_PATH_UNCONSUMED_OR_UNRELATED_CHANGE')
    proof={'schema':CONTRACT,'requested_leaves':requested,'completed_leaves':requested,
        'before_sha256':digest(before),'after_sha256':digest(after),
        'parent_sha256':digest(parent),'source_bindings':deepcopy(source_bindings),
        'only_existing_chart_requests_replaced':True,'policy':POLICY}
    if empty_contract:
        proof.update(empty_surface_contract=empty_contract,verified_empty_surfaces=empty,
            source_declared_surfaces_unchanged=True)
    if routing is not None:
        proof.update(surface_routing=routing,verified_empty_surfaces=routing['retained_empty_surfaces'],
            source_declared_surfaces_unchanged=not routing['changes'],
            only_existing_chart_requests_replaced=not routing['changes'],
            policy=routing['policy'])
    return proof
