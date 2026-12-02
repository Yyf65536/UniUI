"""Execute upstream SwinB GroundingDINO + SAM ViT-H and upstream containment filter.

CPU inference is upstream's non-CUDA default. SAM boxes are processed in batches
of four solely to bound RAM; each box is independent. No detector substitutions.
Original crop code mistakenly passes OpenCV BGR to PIL RGB; fix color channel
order here. Retain masks and exact detector boxes. Native cropped source is used
so the original 160-pixel icon/text rule is not rescaled silently.
"""
from .common import *
import sys,time,importlib.util,fcntl
import numpy as np
from PIL import Image

def main():
 lock=(N/'perception.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 import torch,cv2
 from lang_sam import LangSAM
 from groundingdino.models import build_model
 from groundingdino.util.slconfig import SLConfig
 from groundingdino.util.utils import clean_state_dict
 torch.set_num_threads(4)
 weights=ROOT/'.local/declarui-weights'
 def local_dino(self):
  args=SLConfig.fromfile(str(weights/'GroundingDINO_SwinB.cfg.py'));args.device='cpu'
  model=build_model(args)
  ckpt=torch.load(weights/'groundingdino_swinb_cogcoor.pth',map_location='cpu',weights_only=False)
  state=model.load_state_dict(clean_state_dict(ckpt['model']),strict=False)
  save(N/'DINO_LOAD.json',dict(missing=list(state.missing_keys),unexpected=list(state.unexpected_keys)))
  model.eval();self.groundingdino=model
 def bounded_sam(self,image,boxes):
  self.sam.set_image(np.asarray(image))
  transformed=self.sam.transform.apply_boxes_torch(boxes,np.asarray(image).shape[:2]);out=[]
  for b in transformed.split(4):
   masks,_,_=self.sam.predict_torch(point_coords=None,point_labels=None,boxes=b.to(self.sam.device),multimask_output=False)
   out.append(masks.cpu())
  return torch.cat(out)
 LangSAM.build_groundingdino=local_dino;LangSAM.predict_sam=bounded_sam
 spec=importlib.util.spec_from_file_location('upstream_dedup',UP/'Scripts/data_preprocess/component_extraction/lang-segment-anything/deduplicate_split_img.py')
 dedup=importlib.util.module_from_spec(spec);spec.loader.exec_module(dedup)
 print('loading original SwinB / SAM ViT-H CPU',flush=True)
 model=LangSAM(ckpt_path=str(weights/'sam_vit_h_4b8939.pth'))
 sources=read(SOURCES)
 for p in PAGES:
  dest=N/'perception'/p;receipt=sources[p]['receipt']
  if (dest/'RESULT.json').exists():
   old=read(dest/'RESULT.json');assert sha(receipt['native_content'])==old['source_sha256'];continue
  dest.mkdir(parents=True,exist_ok=True);t=time.monotonic();print('perception',p,'start',flush=True)
  assert sha(receipt['native_content'])==receipt['native_content_sha256']
  im=Image.open(receipt['native_content']).convert('RGB')
  with torch.inference_mode():masks,boxes,phrases,logits=model.predict(im,'icon.button.text')
  np.savez_compressed(dest/'masks.npz',masks=masks.numpy())
  (dest/'position.txt').write_text(''.join(' '.join(map(str,b))+'\n' for b in boxes.tolist()))
  trees,roots=dedup.main(str(dest/'position.txt'))
  crops=[];empty=[]
  for i in roots:
   mask=masks[i-1].numpy().astype('uint8')*255;x,y,w,h=cv2.boundingRect(mask)
   if not w or not h:empty.append(i);continue
   rgba=np.dstack([np.asarray(im),mask]);crop=Image.fromarray(rgba,'RGBA').crop((x,y,x+w,y+h))
   path=dest/f'{i}.png';crop.save(path)
   crops.append(dict(id=i,path=str(path),sha256=sha(path),detector_box=boxes[i-1].tolist(),mask_crop=[x,y,x+w,y+h],phrase=phrases[i-1]))
  result=dict(page=p,status='success',source=receipt['native_content'],source_sha256=sha(receipt['native_content']),
   detector='GroundingDINO SwinB cogcoor',segmenter='SAM ViT-H',prompt='icon.button.text',box_threshold=.29,text_threshold=.25,
   native_size=list(im.size),boxes=boxes.tolist(),phrases=phrases,detector_logits=logits.tolist(),retained_ids=roots,
   empty_masks=empty,crops=crops,seconds=time.monotonic()-t)
  save(dest/'RESULT.json',result);print('perception',p,'boxes',len(boxes),'crops',len(crops),'seconds',round(result['seconds'],1),flush=True)
  del masks,boxes,im
 save(N/'PERCEPTION_COMPLETE.json',dict(pages=PAGES,results={p:sha(N/'perception'/p/'RESULT.json') for p in PAGES}))
if __name__=='__main__':main()
