"""Source-only chart completion of a validated immutable DSL skeleton."""
from copy import deepcopy
import hashlib
import json
import math
import re

from .chart_geometry import validate_chart
from .fullpage_metrics import load_srgb
from .group_checkpoints import digest
from .grouping import sha
from .io_utils import encode_image,write_json,write_text
from .llm import with_retries
from .source_response_boundary import parse_source_object_response

CONTRACT='source_split_charts_v1'


class ChartCompletionRejected(ValueError):pass


def chart_response_diagnostics(response):
    """Bounded actionable schema facts; do not rewrite model primitives."""
    from .local_component_edits import chart_issue_details
    chart=response.get('chartGeometry') if isinstance(response,dict) else None
    issues=chart_issue_details(chart);result={'expected_response_keys':['source_digest','leaf_id','chartGeometry'],
        'expected_chart_keys':['version','polylines','rects'],
        'expected_polyline_keys':['points','color','width'],'expected_rect_keys':['box','color'],
        'rect_format':'Each rect is an object {box:[x,y,w,h],color:#RRGGBB}; not a tuple, not separate x/y/w/h. Positive w/h, normalized0..1, fits leaf. Zero-height source intervals need no filled rect.',
        'invalid_polylines_count':len(issues['invalid_polylines']),
        'invalid_rectangles_count':len(issues['invalid_rectangles'])}
    for key,label in (('polylines','invalid_polylines'),('rects','invalid_rectangles')):
        samples=[]
        for item in issues[label][:8]:
            primitive=chart[key][item['index']]
            samples.append({**item,'observed_type':type(primitive).__name__,
                'observed_keys':sorted(primitive) if isinstance(primitive,dict) else None})
        result[label+'_examples']=samples
    return result


def chart_hint(parent):
    text=parent.get('description','')
    return bool(isinstance(text,str) and re.search(r'\b(chart|graph|histogram|plot|waveform)\b|图表|折线|曲线|柱状|波形',text,re.I))


def chart_requests(children,parent,empty_surface_contract=None):
    from .source_empty_chart_surface import declared_surfaces
    empty_surfaces=declared_surfaces(children,empty_surface_contract)
    requests=[];seen=set()
    for node in children:
        if node['id'] in seen:raise ValueError('SPLIT_CHART_DUPLICATE_LEAF')
        seen.add(node['id']);props=node.get('properties',{})
        if not isinstance(props,dict):raise ValueError('SPLIT_CHART_PROPERTIES')
        if 'chartGeometry' in props:raise ValueError('SPLIT_CHART_SKELETON_ALREADY_HAS_GEOMETRY')
        request=props.get('chartRequest')
        if request is None:continue
        if (node.get('type')!='image' or not isinstance(request,dict) or set(request)!={'kind','description'}
                or request['kind'] not in ('polyline','vertical_bars')
                or not isinstance(request['description'],str) or not request['description'].strip()):
            raise ValueError('SPLIT_CHART_REQUEST_SCHEMA')
        requests.append(node['id'])
    if chart_hint(parent) and not requests and not empty_surfaces:
        raise ValueError('SPLIT_CHART_SOURCE_HINT_UNFULFILLED')
    return requests


def apply_chart_completion(children,response,leaf_id):
    original=digest(children)
    if (not isinstance(response,dict) or set(response)!={'source_digest','leaf_id','chartGeometry'}
            or response['source_digest']!=original or response['leaf_id']!=leaf_id):
        raise ValueError('SPLIT_CHART_RESPONSE_BINDING')
    target=next((node for node in children if node['id']==leaf_id),None)
    if target is None or 'chartRequest' not in target.get('properties',{}):
        raise ValueError('SPLIT_CHART_TARGET_NOT_REQUESTED')
    geometry=response['chartGeometry'];validate_chart(geometry)
    kind=target['properties']['chartRequest']['kind']
    if geometry['version']!=1 or (kind=='polyline' and not geometry['polylines']) or (kind=='vertical_bars' and not geometry['rects']):
        raise ValueError('SPLIT_CHART_KIND_MISMATCH')
    value=deepcopy(children);accepted=next(node for node in value if node['id']==leaf_id)
    del accepted['properties']['chartRequest'];accepted['properties']['chartGeometry']=deepcopy(geometry)
    restored=deepcopy(value);restored_target=next(node for node in restored if node['id']==leaf_id)
    del restored_target['properties']['chartGeometry']
    restored_target['properties']['chartRequest']=deepcopy(target['properties']['chartRequest'])
    if restored!=children:raise ValueError('SPLIT_CHART_UNRELATED_CHANGE')
    return value,{'leaf_id':leaf_id,'source_digest':original,'result_digest':digest(value),
        'only_chart_request_replaced':True,'unrelated_nodes_and_all_style_content_unchanged':True}


def complete_chart_leaves(children,parent,sample,canvas,client,retry,prompts,directory,
                          spend_repair,leaf_limit,response_contract=None,
                          empty_surface_contract=None,source_bindings=None):
    from .chart_response_contract import CONTRACT as RESPONSE_CONTRACT,normalize,prompt_suffix,schema_facts
    if response_contract not in (None,RESPONSE_CONTRACT):
        raise ValueError('UNKNOWN_CHART_RESPONSE_CONTRACT')
    from .source_empty_chart_surface import declared_surfaces,observation_surfaces,verify,ROUTING_CONTRACTS
    empty_surfaces=declared_surfaces(children,empty_surface_contract)
    requests=chart_requests(children,parent,empty_surface_contract)
    if len(requests)+len(empty_surfaces)>leaf_limit:raise ChartCompletionRejected('SPLIT_CHART_PAGE_LEAF_LIMIT')
    capacity_leaves=requests+empty_surfaces
    value=deepcopy(children);records=[]
    empty_records=[]
    for leaf_id in observation_surfaces(children,empty_surface_contract):
        group_image=directory.parent/'native-crop.png'
        if not group_image.exists():group_image=directory.parent/'crop.png'
        work=directory.parent/('empty-surface-verification-'+directory.name.rsplit('-',1)[-1])/hashlib.sha256(leaf_id.encode()).hexdigest()[:16]
        try:
            record=verify(value,parent,sample,leaf_id,client,work,empty_surface_contract,
                source_bindings or {},group_image)
        except (ValueError,TypeError,KeyError) as exc:
            raise ChartCompletionRejected('SPLIT_EMPTY_SURFACE_REJECTED:'+leaf_id+':'+str(exc)) from exc
        empty_records.append(record)
    routing=None
    if empty_surface_contract in ROUTING_CONTRACTS:
        from .source_chart_surface_routing import route_surfaces
        value,routing=route_surfaces(value,empty_records,parent,source_bindings or {},empty_surface_contract)
        requests=chart_requests(value,parent,empty_surface_contract)
    if not requests and not empty_surfaces:
        audit={'schema':CONTRACT,'requested_leaves':[],
            'initial_skeleton_sha256':digest(children),'completed_skeleton_sha256':digest(value),'records':[]}
        if empty_surface_contract:
            audit.update(empty_surface_contract=empty_surface_contract,empty_surface_records=[],empty_surfaces=[])
        if routing is not None:
            audit.update(surface_routing=routing,capacity_leaf_ids=capacity_leaves)
        return value,audit
    canonical,_=load_srgb(sample.screenshot,assume_untagged_srgb=True)
    native,_=load_srgb(sample.native_screenshot or sample.screenshot,assume_untagged_srgb=True)
    sx,sy=native.width/canonical.width,native.height/canonical.height
    ox,oy=parent['style']['offset']
    for leaf_id in requests:
        leaf=next(node for node in value if node['id']==leaf_id);style=leaf['style'];x,y=style['offset']
        w,h=style['width'],style['height'];box=[ox+x,oy+y,ox+x+w,oy+y+h]
        work=directory/hashlib.sha256(leaf_id.encode()).hexdigest()[:16];work.mkdir(parents=True,exist_ok=False)
        native_box=[math.floor(box[0]*sx),math.floor(box[1]*sy),math.ceil(box[2]*sx),math.ceil(box[3]*sy)]
        native.crop(native_box).save(work/'source-native-chart.png')
        canonical.crop((math.floor(box[0]),math.floor(box[1]),math.ceil(box[2]),math.ceil(box[3]))).save(work/'source-chart.png')
        binding={'leaf_id':leaf_id,'source_digest':digest(value),'kind':leaf['properties']['chartRequest']['kind'],
            'description':leaf['properties']['chartRequest']['description'],'canonical_leaf_xywh':[x,y,w,h],
            'canonical_page_xyxy':box,'native_crop_xyxy':native_box,'native_pixels_per_canonical_pixel':[sx,sy],
            'source_native_crop_sha256':sha(work/'source-native-chart.png'),
            'native_crop_origin_in_leaf':[(native_box[0]/sx)-box[0],(native_box[1]/sy)-box[1]],
            'group_labels':[{'text':node.get('properties',{}).get('text'),'style':node['style']}
                for node in value if 'text' in node.get('properties',{})]}
        if response_contract:binding['response_contract']=response_contract
        write_json(work/'source-binding.json',binding);write_json(work/'frozen-skeleton.json',value)
        example={'version':1,'polylines':[{'points':[[0,.4],[.2,.3],[1,.6]],'color':'#333333','width':.7}],'rects':[]}
        if binding['kind']=='vertical_bars':
            example={'version':1,'polylines':[],
                'rects':[{'box':[.1,.3,.02,.6],'color':'#2EAA4E'}]}
        prompt=prompts.render('dsl_synthesis/source_chart_completion.md',
            chart_binding=json.dumps(binding,ensure_ascii=False),output_example=json.dumps({
                'source_digest':binding['source_digest'],'leaf_id':leaf_id,'chartGeometry':example},ensure_ascii=False))
        if response_contract:prompt+=prompt_suffix(binding['kind'])
        attempts=[];last_error=None
        for attempt in range(2):
            write_text(work/f'attempt-{attempt}-prompt.txt',prompt)
            content=[{'text':prompt},{'text':'CLEAN SOURCE CHART LEAF: only the named chart; not a generated image'},
                {'image':'data:image/png;base64,'+encode_image(work/'source-native-chart.png')},
                {'text':'CLEAN SOURCE GROUP: labels are independently owned sibling leaves; never draw them in the chart'},
                {'image':'data:image/png;base64,'+encode_image(directory.parent/'crop.png')}]
            response=with_retries(client,[{'role':'user','content':content}],True,retry)
            write_text(work/f'attempt-{attempt}.txt',response)
            parsed=None
            try:
                parsed,boundary=parse_source_object_response(response)
                if response_contract:write_json(work/f'attempt-{attempt}-parsed.json',parsed)
                normalized,normalization=normalize(parsed,binding['kind'],response_contract)
                if response_contract:
                    write_json(work/f'attempt-{attempt}-normalized.json',normalized)
                    write_json(work/f'attempt-{attempt}-normalization.json',normalization)
                completed,proof=apply_chart_completion(value,normalized,leaf_id)
                record={'attempt':attempt,'accepted':True,'boundary':boundary,'proof':proof}
                if response_contract:record['response_normalization']=normalization
                attempts.append(record)
                value=completed;last_error=None;break
            except (ValueError,TypeError,KeyError) as exc:
                last_error=str(exc);details=chart_response_diagnostics(parsed)
                if response_contract:details.update(schema_facts(parsed))
                attempts.append({'attempt':attempt,'accepted':False,'error':last_error,'schema_diagnostics':details})
                write_json(work/'validation.json',attempts)
                if attempt or not spend_repair():break
                prompt+='\nRepair ONLY this chart geometry JSON; frozen skeleton/source_digest/leaf_id unchanged. Error:\n'+last_error+'\nACTIONABLE SCHEMA FACTS (not replacement geometry):\n'+json.dumps(details,ensure_ascii=False)+'\nPRIOR RESPONSE:\n'+response
        write_json(work/'validation.json',attempts)
        if last_error:raise ChartCompletionRejected('SPLIT_CHART_REJECTED:'+leaf_id+':'+last_error)
        records.append({'leaf_id':leaf_id,'attempts':attempts,'source_binding':binding})
    audit={'schema':CONTRACT,'requested_leaves':requests,'initial_skeleton_sha256':digest(children),
        'completed_skeleton_sha256':digest(value),'records':records,
        'policy':'Source pixels only; no output/score input. Only chartRequest replaced by validated chartGeometry. Skeleton styles, text, IDs, order and other leaves unchanged.'}
    if response_contract:audit['response_contract']=response_contract
    if empty_surface_contract:
        audit.update(empty_surface_contract=empty_surface_contract,
            empty_surface_records=empty_records,empty_surfaces=empty_surfaces)
    if routing is not None:
        audit.update(surface_routing=routing,capacity_leaf_ids=capacity_leaves)
    return value,audit
