"""Identical Terra58 transport with the two explicitly requested model IDs."""
from copy import deepcopy
import json
MODELS=('gpt-5.6-luna','gpt-6.1-terra')
def transport_body(body):
    assert body['model'] in MODELS and body['max_output_tokens']==16384
    assert body['reasoning']=={'effort':'low'} and body['store'] is False
    result=deepcopy(body);schema=result['text']['format']['schema']
    result['input'][0]['content'].append({'type':'input_text','text':
        'Return exactly one JSON object matching this schema; no prose or Markdown. JSON SCHEMA:\n'+json.dumps(schema,ensure_ascii=False)})
    result['text']['format']={'type':'json_object'}
    return result
