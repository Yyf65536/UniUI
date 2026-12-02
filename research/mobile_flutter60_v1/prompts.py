"""Author Flutter prompts, with the SAME Flutter contract used by saved Direct."""
from .common import *
from mobile_declarui20_v1.prompts import request
from mobile_flutter20_v1.direct import CODE_INSTRUCTION
def types(page,crops):
 prompt=(UP/'Scripts/data_preprocess/component_extraction/component_analysis/prompt_repo/Flutter_Split2TypePrompt.txt').read_text()
 src=read(SOURCES)[page]['receipt']['reference']
 return request(prompt,[('Complete application screenshot',src)]+[(f'Component {c["id"]}',c['path']) for c in crops],'description')
def generation(page,description):
 canvas=read(SOURCES)[page]['receipt']['canvas'];dimensions=str(canvas[0])+' by '+str(canvas[1])
 ptg=dict(N=[dict(id='Generated',name='Application screen',type='single_page',props={})],E=[])
 template=(UP/'Scripts/code_generation/utils/prompt_templates/Flutter/FirstPrompt.txt').read_text()
 prompt=template.format(UItype='Flutter',node_id='Generated',navigation_list=[],component_type=description,PTG=json.dumps(ptg))
 prompt+='\n\nSINGLE-PAGE BENCHMARK INTEGRATION (takes precedence for harness compatibility only):\n'+CODE_INSTRUCTION
 prompt+='\nCanvas is exactly '+dimensions+' logical pixels. PTG has one node and no edges, so no navigation wrapper is needed. The common harness supplies main.dart and MaterialApp. Export GeneratedScreen with optional callbacks. Replace the upstream template.png asset requirement with neutral bounded artwork footprints and built-in icons, as for all compared arms. Preserve every visible application label, control and its position. Return complete Dart in the dart JSON field.'
 src=read(SOURCES)[page]['receipt']['reference']
 return request(prompt,[('Complete application screenshot',src)],'dart'),ptg
def repair(page,code,errors):
 canvas=read(SOURCES)[page]['receipt']['canvas'];dimensions=str(canvas[0])+'x'+str(canvas[1])
 template=(UP/'Scripts/code_generation/utils/prompt_templates/RefineCompileErrorPrompt.txt').read_text()
 prompt=template.format(compile_error_log=errors,error_filename='GeneratedScreen.dart',error_code=code)
 prompt+='\nSINGLE-PAGE BENCHMARK: '+CODE_INSTRUCTION+'\nPreserve the '+dimensions+' canvas and all content. Fix only the supplied compiler/interface errors. No visual redesign or score selection. Return complete Dart in the dart field without @@@ filename markers.'
 return request(prompt,[],'dart')

