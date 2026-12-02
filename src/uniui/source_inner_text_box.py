"""Declared inner text frames and one owner per coupled control label.

This is a response representation contract, not inferred OCR ownership. Old
untagged arrays are never guessed, clipped, moved or silently deduplicated.
"""
from copy import deepcopy

from .group_checkpoints import digest
from .source_box_skeleton import finite

CONTRACT = 'source_typed_inner_text_box_v1'
POLICY = ('FULL responses declare textBox frame and representation explicitly; '
    'exact conversion to the existing surface-local XYWH only. A coupled '
    'button label has one renderer: inline or an explicit existing textDelegate. '
    'No inferred frame, source occurrence, content deletion, clamp, extra call '
    'or relaxed original source/schema/bounds gate.')


def validate_config(config):
    value=config.get('local_inner_text_box_contract')
    if value is None:return None
    if value!=CONTRACT:raise ValueError('UNKNOWN_SOURCE_INNER_TEXT_BOX_CONTRACT')
    required={'local_coordinate_frame':'group_v2',
        'local_coordinate_contract':'declared_source_frame_v1',
        'local_object_contract':'json_object_v2',
        'local_structure':'semantic_leaves_v1',
        'local_skeleton_schema_contract':'source_shallow_schema_v1',
        'local_response_boundary_contract':'source_json_boundary_v1',
        'local_box_skeleton_contract':'source_group_ltrb_skeleton_v1',
        'local_chart_request_path_contract':'source_chart_request_path_v1',
        'local_chart_completion_contract':'source_split_charts_v1',
        'source_content_contract':'source_execution_v2'}
    if any(config.get(k)!=v for k,v in required.items()):
        raise ValueError('INNER_TEXT_BOX_REQUIRES_BOUND_DECLARED_SHALLOW_SOURCE')
    return value


def prompt_suffix(contract):
    if contract!=CONTRACT:raise ValueError('UNKNOWN_SOURCE_INNER_TEXT_BOX_CONTRACT')
    return ('\nTYPED INNER TEXT AND LABEL OWNER OVERRIDE '+CONTRACT+': In every '
        'FULL skeleton or canonical repair, optional properties.textBox MUST be '
        '{coordinate_frame:"surface_px" or "group_px",representation:"xywh" '
        'or "ltrb",box:[four finite numbers]}. Never use an untagged array. '
        'surface_px is relative to THIS leaf surface; group_px is canonical '
        'GROUP pixels, never native pixels or page pixels. LTRB means left,top,'
        'right,bottom; XYWH means x,y,width,height. The program converts exactly '
        'to the existing surface-local XYWH, without clamp/rounding. The inner '
        'text box must fit its unchanged surface using the original 2px tolerance. '
        'No textBox is required when the whole surface already lays out the label. '
        'A button-owned label MUST NOT also be emitted as an independent text '
        'with the same exact literal and nonempty semantic_item. Instead choose '
        'one explicit renderer: inline button text, a text-free container plus '
        'text sibling, or button properties.textDelegate pointing to its ONE '
        'matching text sibling (no textBox/textRuns on the delegated button). '
        'Do not delete real repeated occurrences or invent distinct semantic tags '
        'to evade ownership; each real source occurrence remains independently '
        'source-validated. Existing geometry/component PATCH responses keep their '
        'original canonical XYWH arrays and permissions, NOT typed objects. '
        'All other schema, chart, source, content, paint and repair rules remain.\n')


def label_owners(children):
    """Only explicitly coupled labels, not global same-word deduplication."""
    ids={n['id']:n for n in children};rows=[]
    for node in children:
        p=node.get('properties',{})
        if node.get('type')!='button' or not isinstance(p.get('text'),str):continue
        literal=p['text'];item=p.get('semantic_item')
        peers=[n['id'] for n in children if n.get('type')=='text'
            and n.get('properties',{}).get('text')==literal
            and isinstance(item,str) and item.strip()
            and n.get('properties',{}).get('semantic_item')==item]
        delegate=p.get('textDelegate')
        if 'textDelegate' in p:
            target=ids.get(delegate) if isinstance(delegate,str) else None
            if (target is None or target is node or target.get('type')!='text'
                    or target.get('properties',{}).get('text')!=literal
                    or 'textDelegate' in target.get('properties',{})
                    or 'textBox' in p or 'textRuns' in p):
                raise ValueError('INNER_TEXT_BOX_INVALID_DELEGATION:'+node['id'])
            if any(peer!=delegate for peer in peers):
                raise ValueError('INNER_TEXT_BOX_MULTIPLE_LABEL_OWNERS:'+node['id'])
            owner=delegate
        else:
            if peers:raise ValueError('INNER_TEXT_BOX_MULTIPLE_LABEL_OWNERS:'+node['id'])
            owner=node['id']
        rows.append({'button_id':node['id'],'literal':literal,
            'semantic_item':deepcopy(item),'render_owner':owner,
            'delegate':delegate,'coupled_text_ids':peers})
    return rows


def _surface(node,frame,parent):
    style=node.get('style')
    if not isinstance(style,dict):raise ValueError('INNER_TEXT_BOX_SURFACE_STYLE')
    if 'box' in node:
        b=node['box']
        if (frame!='group_px' or any(k in style for k in ('offset','width','height'))
                or not isinstance(b,list) or len(b)!=4 or not all(finite(v) for v in b)):
            raise ValueError('INNER_TEXT_BOX_SURFACE_GEOMETRY')
        x,y,r,bottom=b;w,h=r-x,bottom-y
    else:
        off=style.get('offset');w,h=style.get('width'),style.get('height')
        if not isinstance(off,list) or len(off)!=2 or not all(finite(v) for v in [*off,w,h]):
            raise ValueError('INNER_TEXT_BOX_SURFACE_GEOMETRY')
        x,y=off
        if frame=='canvas_px':
            origin=parent.get('style',{}).get('offset')
            if not isinstance(origin,list) or len(origin)!=2 or not all(finite(v) for v in origin):
                raise ValueError('INNER_TEXT_BOX_PARENT_ORIGIN')
            x-=origin[0];y-=origin[1]
    if not all(finite(v) for v in (x,y,w,h)) or min(w,h)<=0:
        raise ValueError('INNER_TEXT_BOX_SURFACE_GEOMETRY')
    return [x,y,w,h]


def normalize(response,parent,source_bindings,contract=None,*,label_owner_contract=None):
    if contract is None:return response,None
    if contract!=CONTRACT:raise ValueError('UNKNOWN_SOURCE_INNER_TEXT_BOX_CONTRACT')
    if (not isinstance(response,dict) or not isinstance(response.get('children'),list)
            or response.get('coordinate_frame') not in ('group_px','canvas_px')):
        raise ValueError('INNER_TEXT_BOX_ENVELOPE')
    # Opt-in diagnostics only. V1 normalization and old proof replay stay exact.
    from .source_explicit_label_owner import assess
    label_intent = assess(response,source_bindings,label_owner_contract)
    value=deepcopy(response);changes=[];ids=set()
    for index,node in enumerate(value['children']):
        if not isinstance(node,dict):raise ValueError('INNER_TEXT_BOX_LEAF')
        identity=node.get('id');p=node.get('properties',{})
        if not isinstance(identity,str) or not identity or identity in ids:
            raise ValueError('INNER_TEXT_BOX_LEAF_IDS')
        ids.add(identity)
        if not isinstance(p,dict):raise ValueError('INNER_TEXT_BOX_PROPERTIES')
        if 'textBox' not in p:continue
        declared=p['textBox']
        if (node.get('type') not in ('button','text') or not isinstance(p.get('text'),str)
                or not isinstance(declared,dict)
                or set(declared)!={'coordinate_frame','representation','box'}
                or declared['coordinate_frame'] not in ('surface_px','group_px')
                or declared['representation'] not in ('xywh','ltrb')
                or not isinstance(declared['box'],list) or len(declared['box'])!=4
                or not all(finite(v) for v in declared['box'])):
            raise ValueError('INNER_TEXT_BOX_TYPED_DESCRIPTOR_REQUIRED:'+identity)
        surface=_surface(node,value['coordinate_frame'],parent)
        a,b,c,d=declared['box']
        w,h=(c-a,d-b) if declared['representation']=='ltrb' else (c,d)
        x,y=(a-surface[0],b-surface[1]) if declared['coordinate_frame']=='group_px' else (a,b)
        canonical=[x,y,w,h]
        if (not all(finite(v) for v in canonical) or min(w,h)<=0 or min(x,y)<-2
                or x+w>surface[2]+2 or y+h>surface[3]+2):
            raise ValueError('INNER_TEXT_BOX_GEOMETRY:'+identity)
        p['textBox']=canonical
        changes.append({'index':index,'node_id':identity,'declared':declared,
            'group_surface_xywh':surface,'canonical_surface_xywh':canonical})
    owners=label_owners(value['children'])
    restored=deepcopy(value)
    for change in changes:
        restored['children'][change['index']]['properties']['textBox']=deepcopy(change['declared'])
    if restored!=response:raise ValueError('INNER_TEXT_BOX_UNAUTHORIZED_MUTATION')
    proof={'schema':CONTRACT,'raw_sha256':digest(response),
        'normalized_sha256':digest(value),'parent_sha256':digest(parent),
        'source_bindings':deepcopy(source_bindings),'transforms':changes,
        'label_owners':owners,'all_other_fields_preserved':True,'policy':POLICY}
    if label_intent is not None:proof['explicit_label_owner']=label_intent
    return value,proof
