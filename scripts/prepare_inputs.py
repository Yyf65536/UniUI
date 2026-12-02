#!/usr/bin/env python3
"""Prepare authorized originals using published source-only viewport receipts."""
import argparse,json,hashlib
from pathlib import Path
from PIL import Image,ImageCms
p=argparse.ArgumentParser();p.add_argument('--manifest',type=Path,required=True);p.add_argument('--input',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
records=json.loads(a.manifest.read_text());a.output.mkdir(parents=True,exist_ok=False)
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
receipts=[]
for r in records:
 source=a.input/(str(r['page'])+'.png')
 expected=r.get('source_sha256',r.get('reference_sha256'))
 assert sha(source)==expected,'SOURCE_HASH_MISMATCH:'+str(r['page'])
 with Image.open(source) as im:
  if 'source_size' in r:assert list(im.size)==r['source_size']
  if im.info.get('icc_profile'):
   import io
   im=ImageCms.profileToProfile(im,ImageCms.ImageCmsProfile(io.BytesIO(im.info['icc_profile'])),ImageCms.createProfile('sRGB'),outputMode='RGB')
  else:im=im.convert('RGB')
  im=im.crop(tuple(r.get('crop_xyxy',[0,0,*im.size])))
  im=im.resize(tuple(r['canvas']),Image.Resampling.LANCZOS)
  target=a.output/(str(r['page'])+'.png');im.save(target)
 receipts.append({'page':r['page'],'source_sha256':sha(source),'reference_sha256':sha(target),'matches_recorded_reference_file':sha(target)==r['reference_sha256'],'crop_xyxy':r.get('crop_xyxy'),'canvas':r['canvas']})
(a.output/'PREPARATION.json').write_text(json.dumps(receipts,indent=2)+'\n')
print('Prepared',len(receipts),'sources; exact reference-file hashes',sum(r['matches_recorded_reference_file'] for r in receipts))
