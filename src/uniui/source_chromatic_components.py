"""Bounded source color-ink evidence, never a glyph/paint-box oracle.

Small saturated components excluded by the older region palette are retained.
Pixels, source group and fixed parameters only: no generated DSL/image/score.
"""
from copy import deepcopy
import math
from .group_checkpoints import digest

CONTRACT = 'source_chromatic_extent_inputs_v1'
PARAMETERS = {'minimum_chroma':64, 'palette_bin_width':32, 'palette_max':8,
    'color_tolerance':24, 'anchor_separation':48, 'minimum_native_pixels':16,
    'minimum_canonical_width':3, 'minimum_canonical_height':3,
    'maximum_components':16, 'connectivity':8}
LIMITS = ('Colored pixel envelopes are observations, not complete glyph, control or '
    'background boxes. Saturated ink only; gray/black, weak colors, JPEG noise, '
    'gradients, shadows and disconnected shapes may be absent or split. A crop '
    'edge is not a true boundary. Missing detections do not prove blankness. '
    'No automatic insertion, shrink, fill deletion, ownership or acceptance.')


def validate_config(config):
    flag=config.get('source_chromatic_extent_contract')
    if flag not in (None,CONTRACT):raise ValueError('UNKNOWN_SOURCE_CHROMATIC_EXTENT_CONTRACT')
    if flag and config.get('source_region_evidence_contract')!='source_visible_region_inputs_v1':
        raise ValueError('SOURCE_CHROMATIC_EXTENT_REQUIRES_BOUND_SOURCE_REGIONS')
    return flag


def measure(native,canvas,parent):
    import numpy as np
    from scipy.ndimage import label,find_objects
    if (len(canvas)!=2 or len(parent)!=4 or any(type(v) not in (int,float)
            or not math.isfinite(v) for v in [*canvas,*parent]) or min(canvas)<=0
            or min(parent[:2])<0 or parent[2]>canvas[0] or parent[3]>canvas[1]
            or parent[2]<=parent[0] or parent[3]<=parent[1]):
        raise ValueError('SOURCE_CHROMATIC_FRAME')
    # Multiply before division to preserve exact full-image endpoints.
    nb=[math.floor(parent[0]*native.width/canvas[0]),math.floor(parent[1]*native.height/canvas[1]),
        math.ceil(parent[2]*native.width/canvas[0]),math.ceil(parent[3]*native.height/canvas[1])]
    sx,sy=native.width/canvas[0],native.height/canvas[1]
    crop=np.asarray(native.convert('RGB'))[nb[1]:nb[3],nb[0]:nb[2]].astype(np.int16)
    chroma=crop.max(axis=2)-crop.min(axis=2)
    saturated=chroma>=PARAMETERS['minimum_chroma'];pixels=crop[saturated]
    anchors=[];components=[]
    if len(pixels):
        bins,counts=np.unique(pixels//PARAMETERS['palette_bin_width'],axis=0,return_counts=True)
        for i in np.argsort(-counts,kind='stable'):
            members=pixels[np.all(pixels//PARAMETERS['palette_bin_width']==bins[i],axis=1)]
            color=np.median(members,axis=0).astype(np.int16)
            if any(np.max(np.abs(color-a))<=PARAMETERS['anchor_separation'] for a in anchors):continue
            anchors.append(color)
            if len(anchors)==PARAMETERS['palette_max']:break
        for color in anchors:
            mask=saturated & (np.max(np.abs(crop-color),axis=2)<=PARAMETERS['color_tolerance'])
            labels,_=label(mask,structure=np.ones((3,3),dtype=int))
            for identity,slices in enumerate(find_objects(labels),1):
                if slices is None:continue
                ys,xs=slices;area=int(np.sum(labels[slices]==identity))
                w,h=(xs.stop-xs.start)/sx,(ys.stop-ys.start)/sy
                if (area<PARAMETERS['minimum_native_pixels'] or w<PARAMETERS['minimum_canonical_width']
                        or h<PARAMETERS['minimum_canonical_height']):continue
                components.append({'color_rgb':color.tolist(), 'native_pixel_count':area,
                    'group_xywh':[(nb[0]+xs.start)/sx-parent[0],(nb[1]+ys.start)/sy-parent[1],w,h],
                    'native_page_xyxy':[nb[0]+xs.start,nb[1]+ys.start,nb[0]+xs.stop,nb[1]+ys.stop],
                    'crop_pixel_fraction':area/(crop.shape[0]*crop.shape[1]),
                    'envelope_fill_fraction':area/((xs.stop-xs.start)*(ys.stop-ys.start)),
                    'crop_edge_contacts':[name for name,yes in [('left',xs.start==0),('top',ys.start==0),
                        ('right',xs.stop==crop.shape[1]),('bottom',ys.stop==crop.shape[0])] if yes],
                    'semantic_identity_or_complete_extent_proven':False})
    # Deterministic source-area budget, then spatial presentation. No scores.
    components.sort(key=lambda r:(-r['native_pixel_count'],r['native_page_xyxy'],r['color_rgb']))
    total=len(components);components=components[:PARAMETERS['maximum_components']]
    components.sort(key=lambda r:(r['native_page_xyxy'][1],r['native_page_xyxy'][0],r['color_rgb']))
    return {'schema':CONTRACT,'parameters':deepcopy(PARAMETERS),'canvas':list(canvas),
        'parent_page_xyxy':list(parent),'native_crop_xyxy':nb,
        'native_to_canonical_scale':[sx,sy],'components':components,
        'qualified_component_count':total,'omitted_component_count':total-len(components),
        'saturated_pixel_fraction':int(saturated.sum())/(crop.shape[0]*crop.shape[1]),
        'limits':LIMITS,'measurement_uses_dsl_output_or_scores':False,'automatic_geometry_changes':False}


def bind_measurement(native,source,group_id,box):
    source.check();value=measure(native,source.canvas,box)
    value.update(group_id=group_id,native_sha256=source.manifest['native_sha256'],source_bindings=deepcopy(source.bindings))
    value['measurement_sha256']=digest(value);source.check();return value


def source_prompt(value):
    import json
    view=deepcopy(value)
    for group in view.get('groups',[view]):group.pop('source_bindings',None)
    return ('\nSOURCE CHROMATIC EXTENT EVIDENCE — NOT A GLYPH OR SURFACE ORACLE:\n'
        +json.dumps(view,ensure_ascii=False,allow_nan=False,separators=(',',':'))
        +'\nSeparate the observation window, actual colored glyph, and surrounding surface. '
        'A detector card containing icon plus caption/white space is NOT one solid-colored icon. '
        'Use source pixels to place a compact glyph and its independent text within the unchanged group; '
        'declare a broad backgroundColor only where that broad surface is actually filled in the source. '
        'Do not enlarge a small badge to its card box or place a second wrapper fill behind it. '
        'These tolerant color envelopes are partial hints, not mandatory node targets: preserve holes, '
        'other colors, text, opacity and real large fills; never delete/resize merely from a missing component. '
        'Keep the existing output schema, ownership, chart obligations and repair budget.')
