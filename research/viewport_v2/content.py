"""Resolution-only viewport policy, explicitly allowing application truncation."""
from pathlib import Path
import json
import argparse
from PIL import Image,ImageChops
from app_content_v1.content import sha,save
from uniui.fullpage_metrics import load_srgb
from uniui.canvas import Canvas
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'outputs/uniform-viewport-dsl-v2-20261103'
OLD=ROOT/'outputs/app-content-dsl-smoke-20261103'
PRESETS={(1200,2670):120,(1080,1920):48,(2400,5340):240}

def box_for(size):
    if tuple(size) not in PRESETS:raise ValueError('UNRECOGNIZED_RESOLUTION')
    return (0,PRESETS[tuple(size)],size[0],size[1])

def prepare_all():
    inventory=json.loads((OLD/'FULL_LIBRARY_INVENTORY.json').read_text())
    if (OUT/'sources').exists():raise ValueError('PRESERVE_EXISTING_CROPS')
    receipts=[]
    for r in inventory['rows']:
        source=Path(r['path']);h=sha(source)
        if h!=r['sha256']:raise ValueError('SOURCE_DRIFT:'+str(source))
        im,color=load_srgb(source,assume_untagged_srgb=True)
        if list(im.size)!=r['size']:raise ValueError('SIZE_DRIFT')
        box=box_for(im.size);dest=OUT/'sources'/r['page'];dest.mkdir(parents=True)
        native=dest/'native-content.png';im.crop(box).save(native)
        canvas=Canvas.from_image(native,375);ref=dest/'reference.png';canvas.prepare_image(native,ref)
        assert ImageChops.difference(im.crop(box),Image.open(native).convert('RGB')).getbbox() is None
        receipt={'page':r['page'],'source':str(source),'source_sha256':h,'native_size':r['size'],
                 'content_box_xyxy':list(box),'policy':'fixed_resolution_uniform_viewport_v2',
                 'application_content_may_be_truncated':True,'per_image_exceptions':False,
                 'native_content':str(native),'native_content_sha256':sha(native),'native_content_size':[box[2],box[3]-box[1]],
                 'reference':str(ref),'reference_sha256':sha(ref),'canvas':list(canvas.size),'original_color_policy':color,
                 'transform':{'translation':[0,-box[1]],'scale_xy':[canvas.width/box[2],canvas.height/(box[3]-box[1])]},
                 'generated_output_used':False,'exact_native_crop_pixel_check':True}
        save(dest/'CROP_RECEIPT.json',receipt);receipts.append(receipt)
    assert len(receipts)==381
    save(OUT/'CROP_MANIFEST.json',{'policy':'uniform fixed resolution viewport; not an OS-only segmentation claim',
        'user_authorized_application_truncation':True,'source_inventory':str(OLD/'FULL_LIBRARY_INVENTORY.json'),
        'source_inventory_sha256':sha(OLD/'FULL_LIBRARY_INVENTORY.json'),'count':len(receipts),
        'generation_scope_pages':['4','6'],'receipts':receipts})
    print(json.dumps({'cropped':len(receipts),'generation_scope':['4','6'],'native_pixel_checks':len(receipts)}))
if __name__=='__main__':prepare_all()
