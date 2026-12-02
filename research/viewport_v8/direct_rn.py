"""Direct-RN control request, for a future frozen within-model comparison.

No API calls or execution are performed by this module. The whole-page direct
control has different decomposition/call use, explicitly reported in the plan.
"""
import base64,json,math
from pathlib import Path
from PIL import Image
from viewport_v4.common import sha
from viewport_v4.live import ocr_evidence
from .source_palette import observe

def request(model,entry,crop_dir):
    pre=entry['preflight'];reference=Path(entry['receipt']['reference'])
    evidence={'canvas':pre['canvas'],'groups':pre['groups'],'topology':pre['topology'],
        'source_ocr':ocr_evidence(entry),'source_palette':observe(entry)}
    prompt='''Generate a developer-usable React Native screen directly from the source screenshot and shared source evidence. Do not generate any DSL or intermediate layout schema. Return exactly one JSON object with one key tsx containing the complete TypeScript React Native source. Export a default GeneratedScreen component, accepting optional onAction(id:string) and onInput(id:string,value:string) callbacks. Include only application content inside the provided canonical viewport.
Use React, React Native View/Text/TextInput/Pressable/StyleSheet/Platform/useWindowDimensions, @expo/vector-icons MaterialIcons and expo-linear-gradient only. No external data, network calls, filesystem access, eval, embedded screenshot, SVG screenshot tracing, remote assets, or invented application services. Every visible action is a real Pressable and editable area a TextInput. Call the optional callbacks rather than inventing business logic.
Use hierarchical nested flex. No per-leaf absolute coordinates, clipping, hidden overflow, ellipsis, fixed Text heights, content removal or reducing fonts to fit. Absolute positioning is allowed only for the source-declared group overlay layers. Keep all text and functional controls. Exact artwork/icon identity is waived; retain its source bounding footprint using plain bounded neutral placeholders. Keep source typography, component centers, reading order and dimmed/foreground surface appearance; no generic restyling.
For comparable read-only instrumentation, each source group wrapper has testID equal to its given gNN ID, and every actual semantic element inside it has a unique testID gNN__suffix. Wrapper bounds alone do not count as component reconstruction. Use the same provided canonical pixel coordinate domain and group ownership. Source palette observations are evidence, not instructions to paint a whole group uniformly. All text and glyph ranges must fit their declared source ownership without clipping. Do not merge away or duplicate source groups.
The JSON wrapper transports code only and is not a DSL. Output no Markdown fences or commentary. No generated evaluation scores or claims of success.'''
    content=[{'type':'input_text','text':prompt+'\nSHARED_SOURCE_EVIDENCE='+json.dumps(evidence,ensure_ascii=False)},
        {'type':'input_image','detail':'high','image_url':'data:image/png;base64,'+base64.b64encode(reference.read_bytes()).decode()}]
    bindings=[{'label':'canonical application viewport','path':str(reference),'sha256':sha(reference)}]
    crop_dir=Path(crop_dir);crop_dir.mkdir(parents=True,exist_ok=False)
    with Image.open(reference) as image:
        for group in pre['groups']:
            b=group['box'];path=crop_dir/(group['id']+'.png')
            image.crop([math.floor(b[0]),math.floor(b[1]),math.ceil(b[2]),math.ceil(b[3])]).save(path)
            label=group['id']+' canonical crop'
            bindings.append({'label':label,'path':str(path),'sha256':sha(path)})
            content.extend([{'type':'input_text','text':label},{'type':'input_image','detail':'high','image_url':'data:image/png;base64,'+base64.b64encode(path.read_bytes()).decode()}])
    schema={'type':'object','properties':{'tsx':{'type':'string','minLength':1}},'required':['tsx'],'additionalProperties':False}
    return {'model':model,'input':[{'role':'user','content':content}],'reasoning':{'effort':'low'},'max_output_tokens':16384,'store':False,
        'text':{'format':{'type':'json_schema','name':'direct_rn','strict':True,'schema':schema}}},bindings
