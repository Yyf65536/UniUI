"""GPT Responses request drafts only. No credentials, client, network or retries.

Verified against locally installed OpenAI SDK 3.29.0 Responses.create fields.
This does not prove a model supports strict structured outputs or grant API spend.
"""
import base64
import hashlib
from pathlib import Path
from .contracts import prompt_schema, check_shallow
from .pipeline import evidence_binding

OFFICIAL_ENDPOINT='https://api.openai.com/v1/responses'


def build_draft(preflight, model, images, stage='shallow', shallow=None):
    if not preflight.get('request_ready'):
        raise ValueError('PREFLIGHT_OR_MULTIBATCH_BUDGET_BLOCKED')
    if not isinstance(model,str) or not model.startswith('gpt-'):
        raise ValueError('EXPLICIT_GPT_MODEL_REQUIRED')
    if stage not in ('shallow','local') or (stage=='local' and shallow is None):
        raise ValueError('STAGE_OR_SHALLOW_PLAN')
    if stage=='local' and not check_shallow(shallow,preflight['groups'],normalize=False)['valid']:
        raise ValueError('INVALID_SHALLOW_PLAN')
    content=[{'type':'input_text','text':prompt_schema(stage,preflight['groups'])}]
    import json
    content.append({'type':'input_text','text':json.dumps({'canvas':preflight['canvas'],'source_groups':preflight['groups'],
                    'shallow':shallow},ensure_ascii=False)})
    bindings=[]
    if not images:raise ValueError('SOURCE_IMAGES_REQUIRED')
    for file in images:
        p=Path(file);data=p.read_bytes()
        if not data.startswith(b'\x89PNG\r\n\x1a\n'):raise ValueError('PNG_SOURCE_REQUIRED')
        bindings.append({'path':str(p),'sha256':hashlib.sha256(data).hexdigest()})
        content.append({'type':'input_image','detail':'high','image_url':'data:image/png;base64,'+base64.b64encode(data).decode('ascii')})
    body={'model':model,'input':[{'role':'user','content':content}],
          'instructions':'Reconstruct only visible application content. Input geometry is authoritative. Return only JSON matching the supplied schema. Do not invent content, system bars or undeclared fields.',
          'reasoning':{'effort':'low'},'max_output_tokens':16384,'store':False}
    return {'endpoint':OFFICIAL_ENDPOINT,'body':body,'images':bindings,
            'response_binding':evidence_binding(preflight['groups'],preflight['canvas']),
            'send_authorized':False,'status':'offline_request_draft',
            'structured_output_enforcement':'local validation; server capability not verified'}


def response_text(response):
    """Test response boundaries before any JSON parser; preserve terminal failures."""
    output=response.get('output',[])
    refusals=[c for item in output for c in item.get('content',[]) if c.get('type')=='refusal']
    if refusals:raise ValueError('PROVIDER_REFUSAL_STOP')
    if response.get('status')!='completed':raise ValueError('INCOMPLETE_RESPONSE_STOP')
    text=''.join(c['text'] for item in output for c in item.get('content',[]) if c.get('type')=='output_text')
    if not text.strip():raise ValueError('EMPTY_RESPONSE_STOP')
    return text.strip()
