"""Original-order review contact sheets with visible failure/interruption panels."""
from pathlib import Path
from datetime import datetime,timezone
from PIL import Image,ImageDraw
from viewport_v4.common import read,save,sha
from .ablation_report_v2 import inventory,CONTROLS,OUT
from .image_only_baseline_v1 import MODELS

def main():
    pages,rows=inventory();sources=read(CONTROLS/'SOURCES.json')
    table={(r['model'],r['page']):r for r in rows if r['arm']=='dsl_model_backend'}
    dest=OUT/'all20-backend-final-review';dest.mkdir(exist_ok=True);sheets=[];cells=[]
    width,height=500,360
    for offset in range(0,len(pages),5):
        subset=pages[offset:offset+5];sheet=Image.new('RGB',(4*width,len(subset)*height),'#eeeeee');draw=ImageDraw.Draw(sheet)
        for i,page in enumerate(subset):
            panels=[('source '+page,Path(sources[page]['receipt']['reference']))]
            for model in MODELS:
                row=table[(model,page)];folder=row.get('render_folder');image=Path(folder)/'render/GeneratedScreen.png' if folder else None
                if image:
                    with Image.open(image) as im:assert list(im.size)==sources[page]['receipt']['canvas']
                panels.append((model+' / '+page+' / '+row['render_status'],image))
                cells.append(dict(model=model,page=page,protocol_status=row['render_status'],observed_render_status=row['observed_render_status'],result_file=row['result_file'],result_sha256=row['result_sha256'],image=str(image) if image else None,image_sha256=sha(image) if image else None))
            for j,(label,file) in enumerate(panels):
                x,y=j*width,i*height;draw.rectangle((x,y,x+width-1,y+height-1),outline='#999999');draw.text((x+8,y+8),label,fill='black')
                if file:
                    im=Image.open(file).convert('RGB');im.thumbnail((width-12,height-35));sheet.paste(im,(x+(width-im.width)//2,y+30))
                else:draw.text((x+20,y+130),'NO COMPLETE OUTPUT / retained status',fill='red')
        file=dest/f'original-pages-{offset+1:02d}-{offset+len(subset):02d}.jpg';sheet.save(file,quality=92);sheets.append(str(file))
    save(dest/'TECHNICAL_AUDIT.json',dict(updated_utc=datetime.now(timezone.utc).isoformat(),original_order=pages,cells=cells,sheets=sheets,panels=80,manual_review='pending',scope='All20 original pages and all3 model-backend outputs/statuses. Thumbnails preserve aspect ratio for manual layout review only; metrics use full original unmodified pixels. This is the post-funding final-output review; the earlier funding-suspended gallery is preserved separately.'))
    print('BACKEND_FULL_GALLERY',len(sheets),len(cells),flush=True)

if __name__=='__main__':main()
