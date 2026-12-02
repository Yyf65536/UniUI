"""Lossless empty-marker normalization before the same strict canonical gate."""
from copy import deepcopy
import hashlib
import json
from viewport_v3.errors import parse_json
from .method_v6 import build,enable_typography
from .method_v6 import concise_errors
from .method import decode as original_decode


def strict_decode(text,body,case,group,shallow,arm):
    canonical,report=original_decode(text,body,case,group,shallow,arm)
    if not report['valid']:
        structured=[e if isinstance(e,dict) else dict(stage='direct_validation',code='DIRECT_VALIDATION',message=str(e)) for e in report['issues']]
        report['issues']=concise_errors(structured,body['text']['format']['schema'])
    return canonical,report


def normalize(value,arm):
    value=deepcopy(value);changes=[]
    def remove_empty(obj,path,keys):
        if not isinstance(obj,dict):return
        for key in keys:
            if key in obj and obj[key]==[]:
                del obj[key];changes.append(dict(path=path+'/'+key,operation='remove_empty_transport_alias',before=[]))
    if not isinstance(value,dict):return value,changes
    remove_empty(value,'',('children',) if arm=='dsl' else ('children','nodes'))
    if arm=='dsl' and isinstance(value.get('nodes'),list):
        for i,node in enumerate(value['nodes']):
            if isinstance(node,dict) and isinstance(node.get('id'),str) and isinstance(node.get('parent'),str):
                remove_empty(node,f'/nodes/{i}',('children','nodes'))
    return value,changes


def decode(text,body,case,group,shallow,arm):
    value,errors=parse_json(text,'flat_transport_v9')
    if errors:return strict_decode(text,body,case,group,shallow,arm)
    normalized,changes=normalize(value,arm)
    canonical,report=strict_decode(json.dumps(normalized,ensure_ascii=False),body,case,group,shallow,arm)
    report.update(transport_normalization=changes,original_response_sha256=hashlib.sha256(text.encode()).hexdigest(),
        semantic_payload_rewritten=False,
        normalization_policy='Only empty children/nodes aliases outside the authoritative top-level DSL node list. Never drop text, styles, actions, nonempty descendants, unknown annotations or invalid geometry. Flat parent links remain authoritative; the full canonical validator and compiler still run.')
    if changes:
        _,before=strict_decode(text,body,case,group,shallow,arm)
        report['strict_wire_valid_before_normalization']=before['valid']
    return canonical,report
