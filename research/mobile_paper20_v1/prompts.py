"""Evidence interventions change only declared factors; schemas stay strict."""
import base64,json,math
from copy import deepcopy
from pathlib import Path
from PIL import Image
from viewport_v4.common import sha
from paper_pipeline_v1_1.requests import request as dsl_request, direct_request


def image(path,label):
    path=Path(path)
    return ([dict(type='input_text',text=label),dict(type='input_image',detail='high',image_url='data:image/png;base64,'+base64.b64encode(path.read_bytes()).decode())],
            dict(label=label,path=str(path),sha256=sha(path)))


def source_images(entry,original,dest,crop):
    dest=Path(dest);dest.mkdir(parents=True,exist_ok=True)
    pairs=[('canonical application viewport',Path(entry['receipt']['reference']))]
    if crop:
        with Image.open(entry['receipt']['reference']) as im:
            for i,g in enumerate(original['preflight']['groups']):
                path=dest/f'detail-{i+1:02d}.png';b=g['box']
                if not path.exists():im.crop((math.floor(b[0]),math.floor(b[1]),math.ceil(b[2]),math.ceil(b[3]))).save(path)
                label=(g['id']+' canonical crop') if len(entry['preflight']['groups'])==len(original['preflight']['groups']) else f'anonymous source detail {i+1}'
                pairs.append((label,path))
    return pairs


def replace_images(body,bindings,pairs):
    body=deepcopy(body);blocks=body['input'][0]['content'];labels={x['label'] for x in bindings}
    blocks[:]=[b for b in blocks if b['type']!='input_image' and not (b['type']=='input_text' and b['text'] in labels)]
    binds=[]
    for label,path in pairs:
        content,b=image(path,label);blocks.extend(content);binds.append(b)
    return body,binds


CODE_INSTRUCTION='''Generate a developer-usable React Native application screen from the supplied source. Return a JSON object with exactly one nonempty tsx string, a complete default-exported GeneratedScreen component with optional onAction(id:string) and onInput(id:string,value:string) callbacks. Use only React, react-native View/Text/TextInput/Pressable/StyleSheet/Platform/useWindowDimensions, @expo/vector-icons MaterialIcons, and expo-linear-gradient. No network, filesystem, dynamic evaluation, external services, screenshot embedding, image tracing, remote assets, DOM elements, or third-party imports. Keep every visible label and functional control; editable fields are TextInput, actions Pressable. Use nested flex layout, retain component positions and typography. Do not clip, ellipsize, shrink text or remove content to fit. Exact artwork/icon identity is waived consistently; preserve neutral bounded footprints. Give every semantic element a unique stable testID. Output no Markdown or evaluation claims.'''


def code_body(model,prompt,pairs):
    blocks=[dict(type='input_text',text=CODE_INSTRUCTION+'\n'+prompt)];bindings=[]
    for label,path in pairs:
        content,b=image(path,label);blocks.extend(content);bindings.append(b)
    schema=dict(type='object',properties={'tsx':dict(type='string',minLength=1)},required=['tsx'],additionalProperties=False)
    return dict(model=model,input=[dict(role='user',content=blocks)],reasoning={'effort':'low'},max_output_tokens=16384,store=False,
                text={'format':dict(type='json_schema',name='direct_rn',strict=True,schema=schema)}),bindings


def baseline(model,entry,raw,with_raw):
    data=dict(canvas=entry['preflight']['canvas'])
    if with_raw:data['original_perception']=raw
    return code_body(model,'SOURCE_INPUT='+json.dumps(data,ensure_ascii=False),[('canonical application viewport',Path(entry['receipt']['reference']))])


def curated(model,entry,evidence,original,dest,crop):
    body,bindings=direct_request(model,entry,Path(dest)/'producer-crops',source_advances=evidence)
    return replace_images(body,bindings,source_images(entry,original,Path(dest)/'source-crops',crop))


def feedback(body,bindings,previous,preview,representation):
    b=deepcopy(body);blocks=b['input'][0]['content']
    blocks.append(dict(type='input_text',text='ONE VISUAL REVISION. Compare your own preview with the unchanged source. Repair overall layout, component positions and typography; preserve all source content and constraints. Do not optimize or claim evaluation scores. Return the complete '+representation+' using the same schema. PREVIOUS_OUTPUT='+previous))
    extra,binding=image(preview,'your current rendered result, not the source');blocks.extend(extra)
    return b,bindings+[binding]
