"""Compress repeated rectangular evidence into ordered rows with shared fields."""
from collections import defaultdict

import numpy as np


def compact(image, evidence):
    pixels = np.asarray(image.convert('RGB'))
    height,width = pixels.shape[:2]
    output = {}
    for group, records in evidence.items():
        candidates = defaultdict(list)
        for r in records:
            x1,y1,x2,y2 = r['box']
            if r['flat_color_fraction'] >= .25 or not (0 < x1 < x2 < width and 0 < y1 < y2 < height):
                continue
            color = pixels[y1-1, (x1+x2)//2]
            sides = [pixels[y1-1,x1:x2], pixels[y2,x1:x2], pixels[y1:y2,x1-1], pixels[y1:y2,x2]]
            if not all(np.mean(np.all(edge == color, axis=1)) >= .95 for edge in sides):
                continue
            bands = [s for s in records if s['flat_color_fraction'] >= .82 and s['box'][0]==x1+1
                     and s['box'][2]==x2-1 and y1 < s['box'][1] < s['box'][3] < y2]
            if len(bands) != 2 or bands[0]['box'][3] != bands[1]['box'][1]:
                continue
            key=(x1-1,x2+1,'#%02x%02x%02x'%tuple(color),bands[0]['color'],bands[1]['color'])
            candidates[key].append((y1-1,y2+1,bands[0]['box'][1],bands[0]['box'][3],bands[1]['box'][3],r,bands))
        selected=[(key,tracks) for key,tracks in candidates.items() if len(tracks)>=3]
        if len(selected) != 1:
            output[group]={'other_rectangles':records}
            continue
        key,tracks=selected[0]
        x1,x2,border,head,body=key
        tracks.sort(key=lambda track:track[0])
        if any(a[1] > b[0] for a,b in zip(tracks,tracks[1:])):
            output[group]={'other_rectangles':records}
            continue
        covered=[record for track in tracks for record in [track[5],*track[6]]]
        output[group]=dict(repeated_track=dict(outer_x=[x1,x2], border_1px=border, header_fill=head, body_fill=body,
                          columns=['top','bottom','header_top','header_bottom_body_top','body_bottom'],
                          rows=[list(t[:5]) for t in tracks]),
                           other_rectangles=[r for r in records if r not in covered])
    return output
