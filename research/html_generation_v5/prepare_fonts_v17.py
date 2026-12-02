"""Offline font evidence extension; no model call or reference HTML access."""
from copy import deepcopy
from pathlib import Path
import subprocess
from viewport_v4.common import read,save,sha


def run(previous,destination,node):
    destination.mkdir(exist_ok=False);evidence=destination/'generation-evidence';evidence.mkdir()
    original=previous/'generation-evidence'
    tasks=read(original/'FONT_TASKS.json');extra=[]
    for task in tasks:
        if task['style']['fontFamily']=='system':
            for family in ('Arial','Georgia','Verdana'):
                new=deepcopy(task);new['id']=new['id'].replace(':system:',':'+family+':');new['style']['fontFamily']=family;extra.append(new)
    tasks+=extra;save(evidence/'FONT_TASKS.json',tasks)
    script=Path(__file__).with_name('measure_fonts_v17.cjs')
    subprocess.run([node,str(script),str(evidence/'FONT_TASKS.json'),str(evidence/'FONT_MEASUREMENTS.json')],check=True)
    measured=read(evidence/'FONT_MEASUREMENTS.json');cases=read(original/'SOURCES.json')
    for task,result in zip(tasks,measured['rows'],strict=True):
        assert task['id']==result['id']
        if task['style']['fontFamily'] not in ('Arial','Georgia','Verdana'):continue
        page,gid,ocrid,_,weight=task['id'].split(':');advance=result['lines'][0]['advance'];box=task['lines'][0]['source_box']
        if advance>0:cases[page]['ledger'][gid]['font_hypotheses'][ocrid].append([task['style']['fontFamily'],weight,round(advance,2),round(16*(box[2]-box[0])/advance,2)])
    save(evidence/'SOURCES.json',cases);save(destination/'COHORT.json',read(previous/'COHORT.json'))
    bindings=read(original/'BINDINGS.json')
    for file in (Path(__file__).resolve(),script,evidence/'FONT_TASKS.json',evidence/'FONT_MEASUREMENTS.json',evidence/'SOURCES.json',destination/'COHORT.json'):
        bindings[str(file)]=sha(file)
    save(evidence/'BINDINGS.json',bindings)
    save(destination/'READY.json',dict(previous=str(previous),font_extension='Arial/Georgia/Verdana400/600 measured in the same HTML Chromium backend; all prior candidates and sources retained',new_paid_calls=0,source_selection_unchanged=True))


if __name__=='__main__':
    import sys
    run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),sys.argv[3])
