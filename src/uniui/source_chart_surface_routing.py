"""A bounded source-observed correction of a declared plot's dispatch role.

No output/score input, geometry inference, additional classifier, retry, raster
embedding or whole-group rewrite. Old empty contracts never enable this path.
"""
from copy import deepcopy

from .group_checkpoints import digest
from .source_empty_chart_surface import (ROUTING_CONTRACT,KIND_CONTRACT,ROUTING_CONTRACTS,
    declared_surfaces,observation_surfaces,assess_observation)


POLICY=('Only a once-observed, source-bound declared plain plot may be routed '
    'to its positively observed polyline/vertical_bars kind. Empty stays plain; '
    'other/uncertain rejects. Preserve exact box/styles/IDs/order/other fields '
    'and all siblings. Independent geometry must still pass the original '
    'nonempty schema and immutable merge. Never turn an actual request empty.')
KIND_POLICY=(POLICY+' V4 additionally observes EVERY original chart request once, before any geometry. '
    'Only positive visible polyline/bars permits generation; a different positive '
    'kind changes only its kind/description. Empty/other/uncertain requests reject '
    'without geometry or repair, not silently erased or turned into a blank surface.')


def policy_for(contract):
    return KIND_POLICY if contract==KIND_CONTRACT else POLICY


def route_surfaces(children,records,parent,source_bindings,contract):
    if contract not in ROUTING_CONTRACTS:raise ValueError('SOURCE_SURFACE_ROUTE_REQUIRES_V3_OR_V4')
    declared=declared_surfaces(children,contract)
    observed=observation_surfaces(children,contract)
    if [r.get('leaf_id') for r in records]!=observed:
        raise ValueError('SOURCE_SURFACE_ROUTE_OBSERVATION_ORDER')
    original=digest(children);value=deepcopy(children);changes=[];retained=[]
    for record in records:
        binding=record.get('source_binding',{});proof=record.get('proof',{})
        leaf_id=record['leaf_id'];state=proof.get('observed_data')
        if (binding.get('schema')!=contract or binding.get('source_digest')!=original
                or binding.get('leaf_id')!=leaf_id or binding.get('parent_sha256')!=digest(parent)
                or binding.get('source_bindings')!=source_bindings):
            raise ValueError('SOURCE_SURFACE_ROUTE_SOURCE_BINDING')
        if contract==KIND_CONTRACT:
            original_leaf=next(n for n in children if n['id']==leaf_id)
            original_request=original_leaf.get('properties',{}).get('chartRequest')
            if (binding.get('declared_role')!=('chart_request' if original_request else 'empty_surface')
                    or binding.get('requested_kind')!=(original_request['kind'] if original_request else None)):
                raise ValueError('SOURCE_SURFACE_ROUTE_REQUEST_ROLE')
        # Recompute all semantic proof fields. Its optional metadata proof must
        # also be invertible; the independent audit binds it to the saved raw.
        response={'source_digest':original,'leaf_id':leaf_id,'observed_data':state}
        metadata=proof.get('response_normalization',{}).get('removed_metadata')
        if metadata==[{'field':'type','value':'json_object'}]:response['type']='json_object'
        elif metadata!=[]:raise ValueError('SOURCE_SURFACE_ROUTE_METADATA_PROOF')
        if assess_observation(response,binding)!=proof:
            raise ValueError('SOURCE_SURFACE_ROUTE_OBSERVATION_PROOF')
        if state=='empty':retained.append(leaf_id);continue
        node=next(n for n in value if n['id']==leaf_id)
        before=deepcopy(node)
        request={'kind':state,'description':'Visible SOURCE plot marks observed as '+state}
        if leaf_id not in declared:
            original_request=before['properties']['chartRequest']
            if (binding.get('declared_role')!='chart_request'
                    or binding.get('requested_kind')!=original_request['kind']):
                raise ValueError('SOURCE_SURFACE_ROUTE_REQUEST_ROLE')
            if state==original_request['kind']:continue
            node['properties']['chartRequest']=request
            restored=deepcopy(node);restored['properties']['chartRequest']=deepcopy(original_request)
            if restored!=before:raise ValueError('SOURCE_SURFACE_ROUTE_UNRELATED_FIELD_CHANGE')
            changes.append({'leaf_id':leaf_id,'observed_data':state,'before_leaf_sha256':digest(before),
                'after_leaf_sha256':digest(node),'observation_sha256':proof['observation_sha256'],
                'allowed_changes':['properties.chartRequest'],'chart_request':deepcopy(request)})
            continue
        node['type']='image';node['properties'].pop('emptyChartSurface')
        node['properties'].update(source='source plot',chartRequest=request)
        restored=deepcopy(node);restored['type']=before['type']
        restored['properties'].pop('source');restored['properties'].pop('chartRequest')
        restored['properties']['emptyChartSurface']=deepcopy(before['properties']['emptyChartSurface'])
        if restored!=before:raise ValueError('SOURCE_SURFACE_ROUTE_UNRELATED_FIELD_CHANGE')
        changes.append({'leaf_id':leaf_id,'observed_data':state,'before_leaf_sha256':digest(before),
            'after_leaf_sha256':digest(node),'observation_sha256':proof['observation_sha256'],
            'allowed_changes':['type','properties.emptyChartSurface','properties.source','properties.chartRequest'],
            'chart_request':deepcopy(request)})
    restored=deepcopy(value)
    for change in changes:
        index=next(i for i,n in enumerate(children) if n['id']==change['leaf_id'])
        restored[index]=deepcopy(children[index])
    if restored!=children:raise ValueError('SOURCE_SURFACE_ROUTE_UNRELATED_NODE_CHANGE')
    result={'schema':contract,'before_sha256':original,'after_sha256':digest(value),
        'parent_sha256':digest(parent),'source_bindings':deepcopy(source_bindings),
        'declared_surfaces':declared,'retained_empty_surfaces':retained,'changes':changes,
        'geometry_created':False,'all_boxes_styles_ids_order_and_siblings_unchanged':True,
        'policy':policy_for(contract),'limits':'A fallible source classification and bounded dispatch correction, '
            'not proof of source geometry accuracy, render success or metric improvement.'}
    if contract==KIND_CONTRACT:result['observed_leaves']=observed
    return value,result
