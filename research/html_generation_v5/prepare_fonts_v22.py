"""Shared light-weight and glyph-height evidence; no font classification."""
from copy import deepcopy
from pathlib import Path
import subprocess
from viewport_v4.common import ROOT,read,save,sha


def prepare(node):
    previous=ROOT/'outputs/html20-v21-inputs-20261110'
    destination=ROOT/'outputs/html20-v22-inputs-20261110';destination.mkdir(exist_ok=False)
    evidence=destination/'generation-evidence';evidence.mkdir()
    prior=ROOT/'outputs/html20-v6-inputs-20261110/generation-evidence'
    tasks=read(prior/'FONT_TASKS.json');extra=[]
    for task in tasks:
        if task['style']['fontWeight']=='400':
            for weight in ('100','300'):
                new=deepcopy(task);new['id']=new['id'].rsplit(':',1)[0]+':'+weight
                new['style']['fontWeight']=weight;extra.append(new)
    tasks+=extra;save(evidence/'FONT_TASKS.json',tasks)
    script=Path(__file__).with_name('measure_fonts_v22.cjs')
    subprocess.run([node,str(script),str(evidence/'FONT_TASKS.json'),str(evidence/'FONT_MEASUREMENTS.json')],check=True)
    measured=read(evidence/'FONT_MEASUREMENTS.json');cases=read(previous/'generation-evidence/SOURCES.json')
    # The first four values of old400/600 candidates retain their old meaning.
    # Add measured glyph ink height as column5, then the same fields for100/300.
    for task,result in zip(tasks,measured['rows'],strict=True):
        assert task['id']==result['id']
        page,gid,ocrid,family,weight=task['id'].split(':');line=result['lines'][0]
        advance=line['advance'];height=line['glyph_ink_height'];box=line['source_box']
        assert advance>0 and height>0
        table=cases[page]['ledger'][gid]['font_hypotheses'][ocrid]
        row=[family,weight,round(advance,2),round(16*(box[2]-box[0])/advance,2),round(height,2)]
        if weight in ('400','600'):
            matches=[r for r in table if r[0]==family and r[1]==weight];assert len(matches)==1
            assert row[:4]==matches[0], 'OLD_INTRINSIC_WIDTH_DRIFT'
            matches[0].append(row[4])
        else:table.append(row)
    save(evidence/'SOURCES.json',cases);save(destination/'COHORT.json',read(previous/'COHORT.json'))
    bindings=dict(read(previous/'generation-evidence/BINDINGS.json'))
    for f in [Path(__file__).resolve(),script,evidence/'FONT_TASKS.json',evidence/'FONT_MEASUREMENTS.json',evidence/'SOURCES.json',destination/'COHORT.json']:
        bindings[str(f)]=sha(f)
    save(evidence/'BINDINGS.json',bindings)
    save(destination/'READY.json',dict(status='prepared',new_api_calls=0,source_pages=list(cases),font_tasks=len(tasks),
        change='Same4 generic families; add100/300 weights and actual glyph-ink height at16px. Old400/600 width values preserved. KeepV21 conservative source-ink rows. No named-family expansion or source-font classifier.'))
    print(dict(status='prepared',font_tasks=len(tasks),new_api_calls=0))


if __name__=='__main__':
    import sys
    prepare(sys.argv[1])
