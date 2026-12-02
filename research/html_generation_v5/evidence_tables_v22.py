"""Lossless table factoring for repeated perception records, never model output."""
from copy import deepcopy
import json

TABLE='__records_v22__'
MISSING='__missing_v22__'


def serial(value):return json.dumps(value,ensure_ascii=False,separators=(',',':'))


def guard(value):
    if isinstance(value,dict):
        assert TABLE not in value and MISSING not in value,'RESERVED_EVIDENCE_KEY'
        for v in value.values():guard(v)
    elif isinstance(value,list):
        for v in value:guard(v)


def flatten(value,prefix=()):
    out={}
    for key,item in value.items():
        path=prefix+(key,)
        if isinstance(item,dict) and item:out.update(flatten(item,path))
        else:out[path]=pack(item)
    return out


def assign(target,path,value):
    for key in path[:-1]:target=target.setdefault(key,{})
    target[path[-1]]=value


def pack(value):
    if isinstance(value,dict):return {k:pack(v) for k,v in value.items()}
    if not isinstance(value,list):return value
    plain=[pack(v) for v in value]
    if len(value)<3 or not all(isinstance(v,dict) and v for v in value):return plain
    rows=[flatten(v) for v in value]
    paths=list(dict.fromkeys(p for r in rows for p in r))
    common=[p for p in paths if all(p in r and r[p]==rows[0].get(p) for r in rows)]
    fields=[p for p in paths if p not in common]
    table={TABLE:1,'fields':[list(p) for p in fields],
        'common':[[list(p),rows[0][p]] for p in common],
        'rows':[[r.get(p,{MISSING:1}) for p in fields] for r in rows]}
    # Factoring is only a transport optimization. Do not grow tiny/sparse lists.
    return table if len(serial(table))<len(serial(plain)) else plain


def unpack(value):
    if isinstance(value,list):return [unpack(v) for v in value]
    if not isinstance(value,dict):return value
    if TABLE not in value:return {k:unpack(v) for k,v in value.items()}
    assert set(value)=={TABLE,'fields','common','rows'} and value[TABLE]==1
    result=[]
    for row in value['rows']:
        assert len(row)==len(value['fields']);record={}
        for path,item in value['common']:assign(record,path,unpack(deepcopy(item)))
        for path,item in zip(value['fields'],row):
            if item=={MISSING:1}:continue
            assign(record,path,unpack(item))
        result.append(record)
    return result


def encode(value):
    guard(value);packed=pack(value)
    assert unpack(packed)==value,'EVIDENCE_ROUNDTRIP_FAILED'
    return packed
