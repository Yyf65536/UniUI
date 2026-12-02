#!/usr/bin/env python3
"""Small transparent pixel score demonstration; full paper metrics are separate."""
import argparse,json
from pathlib import Path
import numpy as np
from PIL import Image
from skimage.metrics import structural_similarity
p=argparse.ArgumentParser();p.add_argument('reference',type=Path);p.add_argument('render',type=Path);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
x=np.asarray(Image.open(a.reference).convert('RGB'),dtype=float)/255
y=np.asarray(Image.open(a.render).convert('RGB'),dtype=float)/255
assert x.shape==y.shape==(160,320,3), (x.shape,y.shape)
scores={'ssim_rgb_fullframe_v1':float(structural_similarity(x,y,channel_axis=2,data_range=1.0)),'mae_rgb_01':float(np.abs(x-y).mean()),'rmse_rgb_01':float(np.sqrt(np.mean((x-y)**2))),'scope':'synthetic pixel demonstration; not the 14-metric paper measurement harness'}
assert all(np.isfinite(v) for v in scores.values() if isinstance(v,float))
a.output.write_text(json.dumps(scores,indent=2)+'\n');print(json.dumps(scores))
