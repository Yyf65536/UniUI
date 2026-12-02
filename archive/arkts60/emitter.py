from common import *
from compiler import compile_arkts
from runtime import capture
from mobile_feedback_v17.pipeline import compile_checked
from viewport_v4.gates import gate

class Emitter:
    def __call__(self,folder,shallow,local,entry):
        folder=Path(folder)
        unified,_,rnproof=compile_checked(shallow,local,entry)
        if (folder/'render/GeneratedScreen.json').exists():
            assert read(folder/'unified-dsl.json')==unified,'CACHED_DSL_DRIFT'
            if not (folder/'STRONG_GATE.json').exists():save(folder/'STRONG_GATE.json',gate(unified,read(folder/'render/GeneratedScreen.json')))
            return folder
        folder.mkdir(parents=True,exist_ok=True)
        code,proof=compile_arkts(unified,str(folder.resolve()))
        for name,value in [('shallow',shallow),('local',local),('unified-dsl',unified),('COMPILE_PROOF',proof)]:save(folder/(name+'.json'),value)
        path=folder/'GeneratedScreen.ets';path.write_text(code)
        rendered=capture(path,folder,proof)
        save(folder/'STRONG_GATE.json',gate(unified,rendered))
        save(folder/'EXECUTION_REVIEW.json',{'execution_review_passed':True,'source_sha256':sha(path),'basis':'fixed validated DSL compiler; exact original DSL; native typed build; no model executable code'})
        return folder
