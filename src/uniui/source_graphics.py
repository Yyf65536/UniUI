"""Source-only chart measurement contract, distinct from generated-image repair."""
from copy import deepcopy
import json
from .chart_geometry import number,validate_chart


def chart_prompt(width,height,target_box):
    return f'''Measure the actual simple chart in the original source pixels. No generated output, old curve values or score is supplied.
This GROUP has canonical size {width} x {height}. Approximate target graphic box (canonical local xywh): {json.dumps(target_box)}.
First image shows the full GROUP, second its native-resolution detail, third is a tight original-source crop of the approximate target. The tight crop is reading evidence only, not another coordinate origin. Use original GROUP coordinates for the returned box.
Locate the actual chart plotting bounds; exclude surrounding text labels/controls. Preserve irregular peaks/troughs and their x positions, endpoints, and source stroke thickness/colors. For a detailed financial trace use 96–144 source-informed vertices, denser at irregular turns; don't replace it with generic zigzags. Do not smooth away meaningful dips or invent random samples.
For stacked proportion bars, read actual pixel lengths/color transitions, NOT equal widths or default 50/50. White gaps remain gaps. For volume bars preserve observed irregular height profiles. Keep source gray secondary curves separate from primary colored curves. Grid/baseline lines are separate primitives. Do not include text pixels as chart lines, embed raster data, or trace photos/illustrations.
Return exactly {{"kind":"line_chart","box":[x,y,w,h],"chartGeometry":{{"version":1,"polylines":[{{"points":[[0,0.5],[1,0.4]],"color":"#444444","width":0.6}}],"rects":[]}}}}.
kind is line_chart, proportion_bar, or volume_chart. box must fit the GROUP, with positive width/height. Point coordinates and rectangle xywh are normalized 0..1 within the returned box (not the old target box). Stroke width is canonical px, 0<width<=8. Six-digit hex colors. At most160 points per line,600total,180primitives. Rectangles fit 0..1 and have positive width/height. Use polylines for traces/grid; rects for simple bars; arrays may individually be empty. Do not output a background rectangle. If the graphic is not readable, return {{"unreadable":true}} rather than guessing.'''


def validate_graphic(data,width,height):
    if data=={'unreadable':True}:return data
    if not isinstance(data,dict) or set(data)!={'kind','box','chartGeometry'} or data['kind'] not in ('line_chart','proportion_bar','volume_chart'):
        raise ValueError('SOURCE_GRAPHIC_SCHEMA')
    b=data['box']
    if not isinstance(b,list) or len(b)!=4 or not all(number(v) for v in b) or b[2]<=0 or b[3]<=0:
        raise ValueError('SOURCE_GRAPHIC_BOX')
    if b[0]<-2 or b[1]<-2 or b[0]+b[2]>width+2 or b[1]+b[3]>height+2:
        raise ValueError('SOURCE_GRAPHIC_BOUNDS:'+json.dumps({'box':b,'width':width,'height':height}))
    validate_chart(data['chartGeometry']);return data


def apply_graphic(group,leaf_id,data):
    validate_graphic(data,group['style']['width'],group['style']['height'])
    result=deepcopy(group)
    target=next(n for n in result['children'] if n['id']==leaf_id)
    if target['type'] not in ('image','icon') or 'text' in target.get('properties',{}):raise ValueError('SOURCE_GRAPHIC_REQUIRES_ART_LEAF')
    if data=={'unreadable':True}:return result,{'applied':False,'reason':'unreadable'}
    original=deepcopy(target);b=data['box'];target['style'].update(offset=b[:2],width=b[2],height=b[3])
    target.setdefault('properties',{})['chartGeometry']=deepcopy(data['chartGeometry'])
    # A legacy misplaced field is explicitly migrated, not counted twice.
    misplaced=target.pop('chartGeometry',None)
    return result,{'applied':True,'leaf_id':leaf_id,'before':original,'after':deepcopy(target),
        'misplaced_field_removed':misplaced is not None,'scope':'Source observation; no assertion of independently verified shape correctness.'}
