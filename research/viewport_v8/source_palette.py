"""Source-only dominant color observations; never edits generated styles."""
import math
from collections import Counter
from PIL import Image

def observe(entry):
    observations={}
    with Image.open(entry['receipt']['reference']) as image:
        image=image.convert('RGB')
        for group in entry['preflight']['groups']:
            b=group['box'];crop=image.crop([math.floor(b[0]),math.floor(b[1]),math.ceil(b[2]),math.ceil(b[3])])
            pixels=list(crop.getdata());bins=Counter(tuple(c//16 for c in pixel) for pixel in pixels)
            colors=[]
            for bucket,count in bins.most_common(3):
                members=[p for p in pixels if tuple(c//16 for c in p)==bucket]
                median=tuple(sorted(p[i] for p in members)[len(members)//2] for i in range(3))
                colors.append({'rgb':'#%02x%02x%02x'%median,'pixel_fraction':count/len(pixels)})
            observations[group['id']]={'source_box':b,'dominant_colors':colors,
                'meaning':'measured source pixels including content; not a command to flatten an entire group into this color'}
    return observations
