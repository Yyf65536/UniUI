"""Keep independently valid source items from a failed observation response.

Never clamp boxes, change strings, accept duplicate IDs, or call an invalid
whole response fully validated. Callers explicitly select the final recorded
schema attempt, not whichever response improves output scores.
"""
from collections import Counter
from copy import deepcopy
from .source_witness import validate_witness


def salvage_witness_items(data,width,height):
    if not isinstance(data,dict) or set(data)!={'texts'} or not isinstance(data['texts'],list) or len(data['texts'])>160:
        raise ValueError('PARTIAL_WITNESS_GLOBAL_SCHEMA')
    ids=Counter(i.get('id') for i in data['texts'] if isinstance(i,dict) and isinstance(i.get('id'),str))
    accepted=[];rejected=[]
    for index,item in enumerate(data['texts']):
        try:
            if isinstance(item,dict) and isinstance(item.get('id'),str) and ids[item['id']]>1:
                raise ValueError('DUPLICATE_WITNESS_ID_ALL_OCCURRENCES_REJECTED')
            validate_witness({'texts':[item]},width,height)
            accepted.append(deepcopy(item))
        except ValueError as exc:rejected.append({'index':index,'original':deepcopy(item),'reason':str(exc)})
    return {'texts':accepted},{'schema':'partial-source-witness-v1','original_count':len(data['texts']),
        'accepted_count':len(accepted),'rejected':rejected,
        'whole_response_valid':not rejected,'policy':'No coordinate clamp, literal change, inferred missing item or retry. All independently valid items retained; all rejected original items and reasons preserved.'}
