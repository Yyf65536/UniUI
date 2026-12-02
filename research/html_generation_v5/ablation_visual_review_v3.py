"""Deterministic contact sheets; missing outputs remain visible failure panels."""
from pathlib import Path
from datetime import datetime,timezone
from PIL import Image,ImageDraw
import argparse
from viewport_v4.common import ROOT,read,save,sha
from .ablation_paths_v2 import factorial_root,backend_root
from .ablation_controls_v2 import PILOT
from .image_only_baseline_v1 import MODELS

def main(kind):
    suite=ROOT/'outputs/html20-ablation-suite-20261110';out=suite/f'{kind}-pilot-funded-review';out.mkdir(exist_ok=True)
    control=ROOT/'outputs/html20-ablation-controls-v2-20261110';sources=read(control/'SOURCES.json');cells=[];sheets=[]
    for m in MODELS:
        for p in PILOT:
            entries=[]
            if kind=='budget':
                for arm,version in [('image_only_feedback','controls-v2'),('image_only_budget','budget-v1'),('raw_perception_feedback','controls-v2'),('raw_perception_budget','budget-v1')]:
                    entries.append((arm,ROOT/f'outputs/html20-ablation-{version}-20261110'/m/arm/f'page-{p}/RESULT.json'))
            else:
                entries=[('fixed compiler',factorial_root(1,1)/m/'full'/f'page-{p}/RESULT.json'),('model DSL backend',backend_root(m)/m/f'page-{p}/RESULT.json')]
            if any(not f.exists() for _,f in entries):continue
            panels=[('Source',Path(sources[p]['receipt']['reference']))]
            for label,file in entries:
                r=read(file);render=Path(r['folder'])/'render/GeneratedScreen.png' if r['status']=='rendered' else None
                if render:
                    with Image.open(render) as im:assert list(im.size)==sources[p]['receipt']['canvas']
                cells.append(dict(model=m,page=p,arm=label,result_file=str(file),result_sha256=sha(file),status=r['status'],mapping_contract=r.get('mapping_contract')))
                panels.append((label+' '+r['status'],render))
            src=Image.open(panels[0][1]);w=600;h=round(src.height*w/src.width);sheet=Image.new('RGB',(w*len(panels),h+45),'#eeeeee');draw=ImageDraw.Draw(sheet)
            for i,(label,file) in enumerate(panels):
                draw.text((i*w+7,10),label,fill='black')
                if file:sheet.paste(Image.open(file).convert('RGB').resize((w,h)),(i*w,45))
                else:draw.text((i*w+25,120),'NO VALID OUTPUT - retained failure',fill='red')
            target=out/f'{m}-{p}.jpg';sheet.save(target,quality=88);sheets.append(str(target))
    save(out/'TECHNICAL_AUDIT.json',dict(updated_utc=datetime.now(timezone.utc).isoformat(),kind=kind,planned_mosaics=9,completed_mosaics=len(sheets),cells=cells,sheets=sheets,manual_review='pending',selection='All predeclared pilot pages, all models. No quality-based filtering.'))
    print('CONTACT_SHEETS',kind,len(sheets),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('kind',choices=['budget','backend']);a=p.parse_args();main(a.kind)
