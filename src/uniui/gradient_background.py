"""Lower explicit CSS linear-gradient colors for installed Expo LinearGradient.

This currently supports hex colors, optional all-specified percentage stops,
numeric degree directions and the CSS default downward direction. Unsupported
gradients fail visibly instead of becoming transparent backgroundColor values.
Web angle is exact for the supplied viewport; native parity is not claimed.
"""
import math
import re


def parse_linear_gradient(value,width,height):
    if not isinstance(value,str) or 'gradient(' not in value.lower():return None
    match=re.fullmatch(r'linear-gradient\((.*)\)',value.strip(),re.I)
    if not match:raise ValueError('UNSUPPORTED_DSL_GRADIENT')
    if not all(isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(x) and x>0 for x in (width,height)):
        raise ValueError('INVALID_GRADIENT_VIEWPORT')
    parts=[s.strip()for s in match[1].split(',')];angle=180.
    direction=re.fullmatch(r'([+-]?(?:\d+(?:\.\d*)?|\.\d+))deg',parts[0],re.I)
    if direction:angle=float(direction[1]);parts.pop(0)
    if not math.isfinite(angle):raise ValueError('INVALID_GRADIENT_ANGLE')
    colors=[];locations=[]
    for part in parts:
        stop=re.fullmatch(r'(#[0-9a-f]{8}|#[0-9a-f]{6}|#[0-9a-f]{4}|#[0-9a-f]{3})(?:\s+(\d+(?:\.\d*)?|\.\d+)%)?',part,re.I)
        if not stop:raise ValueError('UNSUPPORTED_DSL_GRADIENT_STOP')
        colors.append(stop[1]);locations.append(float(stop[2])/100 if stop[2]is not None else None)
    if len(colors)<2:raise ValueError('GRADIENT_REQUIRES_TWO_COLORS')
    if any(x is not None for x in locations):
        if any(x is None for x in locations)or any(x<0 or x>1 for x in locations)or locations!=sorted(locations):
            raise ValueError('UNSUPPORTED_DSL_GRADIENT_LOCATIONS')
    else:locations=None
    radians=math.radians(angle%360);dx,dy=math.sin(radians),-math.cos(radians)
    scale=max(abs(dx)/width,abs(dy)/height)
    vx,vy=dx/scale/width,dy/scale/height
    result={'colors':colors,
        'start':{'x':round(.5-vx/2,12),'y':round(.5-vy/2,12)},
        'end':{'x':round(.5+vx/2,12),'y':round(.5+vy/2,12)}}
    if locations is not None:result['locations']=locations
    return result
