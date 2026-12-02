"""Upstream component/type prompt and RN_gpt generation prompt, explicit harness adaptation."""
from .common import *
from mobile_paper20_v1.prompts import image,CODE_INSTRUCTION
def request(prompt,pairs,field):
 blocks=[dict(type='input_text',text=prompt+'\nTransport format: Return a JSON object with exactly one string field named '+field+'. Put the entire requested content into that field. No Markdown wrapper.')];bindings=[]
 for label,path in pairs:
  parts,b=image(path,label);blocks.extend(parts);bindings.append(b)
 schema=dict(type='object',properties={field:dict(type='string',minLength=1)},required=[field],additionalProperties=False)
 return dict(model=MODEL,input=[dict(role='user',content=blocks)],reasoning={'effort':'low'},max_output_tokens=32768,store=False,
  text={'format':dict(type='json_schema',name='declarui_'+field,strict=True,schema=schema)}),bindings
def types(page,crops):
 prompt=(UP/'Scripts/data_preprocess/component_extraction/component_analysis/prompt_repo/RN_Split2TypePrompt.txt').read_text()
 src=read(N/'SOURCES.json')[page]['receipt']['reference']
 return request(prompt,[('Complete application screenshot',src)]+[(f'Component {c["id"]}',c['path']) for c in crops],'description')
def generation(page,description):
 canvas=read(N/'SOURCES.json')[page]['receipt']['canvas'];dimensions=str(canvas[0])+' by '+str(canvas[1])
 ptg=dict(N=[dict(id='Generated',name='Application screen',type='single_page',props={})],E=[])
 template=(UP/'Scripts/code_generation/utils/prompt_templates/RN_gpt/FirstPrompt.txt').read_text()
 prompt=template.format(UItype='React Native',node_id='Generated',component_type=description,PTG=json.dumps(ptg))
 # Preserve original prompt bytes and explicitly state bounded harness substitutions.
 prompt+='\n\nSINGLE-PAGE BENCHMARK INTEGRATION (takes precedence for harness compatibility only):\n'+CODE_INSTRUCTION
 prompt+='\nCanvas is exactly '+dimensions+' logical pixels, already cropped application content. No OS status bar or additional safe-area inset. PTG has one node and no edges: no cross-page navigation or App/navigation wrapper is needed. Export GeneratedScreen. Use the allowed @expo/vector-icons instead of react-native-vector-icons if icons are needed. Replace the upstream snack-icon asset requirement with neutral bounded artwork footprints, consistently with all compared arms. Preserve text, functional controls, positions, colors and sizes. The transport requires the complete TSX in the tsx field.'
 src=read(N/'SOURCES.json')[page]['receipt']['reference']
 return request(prompt,[('Complete application screenshot',src)],'tsx'),ptg
def repair(page,code,errors):
 canvas=read(N/'SOURCES.json')[page]['receipt']['canvas'];dimensions=str(canvas[0])+'x'+str(canvas[1])
 template=(UP/'Scripts/code_generation/utils/prompt_templates/RefineCompileErrorPrompt.txt').read_text()
 prompt=template.format(compile_error_log=errors,error_filename='GeneratedScreen.tsx',error_code=code)
 prompt+='\nSingle-page benchmark: '+CODE_INSTRUCTION+'\nKeep the '+dimensions+' canvas and all prior content. Put only the complete TSX in the tsx field, without the @@@ filename marker.'
 return request(prompt,[],'tsx')
