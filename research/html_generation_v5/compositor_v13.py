"""Source-only flat canvas panels supported by two contained functional cores."""
import numpy as np
from paper_source_rectangles_v1 import observe
from paper_canvas_surface_v1 import surface as original_surface
from .compositor_v11 import enable as previous_enable


def surface(image, groups):
    existing = original_surface(image, groups)
    if existing is not None:
        return existing
    rgb = np.asarray(image.convert('RGB'))
    height, width = rgb.shape[:2]
    candidates = []
    for record in observe(image):
        x1,y1,x2,y2 = record['box']
        area = (x2-x1)*(y2-y1)
        if not (.22*width*height <= area <= .9*width*height and record['flat_color_fraction'] >= .85
                and 0 < x1 < x2 < width and 0 < y1 < y2 < height):
            continue
        fill = tuple(bytes.fromhex(record['color'][1:]))
        inner = (rgb[y1,x1:x2],rgb[y2-1,x1:x2],rgb[y1:y2,x1],rgb[y1:y2,x2-1])
        inside_support = [float(np.mean(np.all(edge==fill,axis=1))) for edge in inner]
        if min(inside_support) < .94:
            continue
        outer = (rgb[y1-1,x1:x2],rgb[y2,x1:x2],rgb[y1:y2,x1-1],rgb[y1:y2,x2])
        outside_colors = [tuple(map(int,edge[len(edge)//2])) for edge in outer]
        outside_support = [float(np.mean(np.all(edge==color,axis=1))) for edge,color in zip(outer,outside_colors)]
        if any(color == fill for color in outside_colors) or min(outside_support) < .94:
            continue
        owners = []
        for group in groups:
            a,b,c,d = group['core_box']
            shared = max(0,min(x2,c)-max(x1,a))*max(0,min(y2,d)-max(y1,b))
            if shared >= .85*(c-a)*(d-b):
                owners.append(group['id'])
        if len(owners) >= 2:
            candidates.append(dict(schema='uniui-canvas-underlay-v1',box=[x1,y1,x2,y2],
                fill=record['color'],border=record['color'],border_width=0,source_groups=owners,
                source_proof=dict(kind='flat_two_core_canvas_panel',flat_fraction=record['flat_color_fraction'],
                    inside_edge_support=inside_support,outside_edge_support=outside_support,
                    outside_colors=['#%02x%02x%02x'%color for color in outside_colors],
                    boundary='Exact observed fill rectangle only. No uniform border is inferred from the possibly different outside-edge colors.')))
    return candidates[0] if len(candidates)==1 else None


def enable():
    previous_enable()
    from paper_pipeline_html_v1 import generation_v2
    generation_v2.surface = surface
