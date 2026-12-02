"""Small, executable chart geometry read from source pixels by perception.

No raster copying, pixel tracing algorithm, invented random samples, smoothing,
or fitting to evaluation scores. Validating this schema proves executability,
not that model-estimated coordinates are faithful to the source.
"""
import json
import math
import re


def number(x):
    try:
        return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)
    except OverflowError:
        return False


def validate_chart(data):
    if isinstance(data,dict) and data.get('version')==2:
        return validate_bar_series(data)
    if not isinstance(data, dict) or set(data) != {'version', 'polylines', 'rects'} or data['version'] != 1:
        raise ValueError('CHART_SCHEMA')
    lines, rects = data['polylines'], data['rects']
    if not isinstance(lines, list) or not isinstance(rects, list) or not 1 <= len(lines)+len(rects) <= 180:
        raise ValueError('CHART_PRIMITIVE_COUNT')

    def unit(v): return number(v) and 0 <= v <= 1
    def color(v): return isinstance(v, str) and re.fullmatch(r'#[0-9a-fA-F]{6}', v)
    points = 0
    for line in lines:
        if not isinstance(line, dict) or set(line) != {'points', 'color', 'width'}:
            raise ValueError('CHART_POLYLINE_SCHEMA')
        pts = line['points']
        if (not isinstance(pts, list) or not 2 <= len(pts) <= 160 or
                any(not isinstance(p, list) or len(p) != 2 or not all(unit(v) for v in p) for p in pts)):
            raise ValueError('CHART_POINTS')
        points += len(pts)
        # Width in canonical leaf pixels, not unit coordinates.
        if not color(line['color']) or not number(line['width']) or not 0 < line['width'] <= 8:
            raise ValueError('CHART_LINE_STYLE')
    if points > 600: raise ValueError('CHART_TOTAL_POINTS')
    for rect in rects:
        if not isinstance(rect, dict) or set(rect) != {'box', 'color'}:
            raise ValueError('CHART_RECT_SCHEMA')
        box = rect['box']
        if (not isinstance(box, list) or len(box) != 4 or not all(unit(v) for v in box)
                or box[2] <= 0 or box[3] <= 0 or box[0]+box[2] > 1+1e-9
                or box[1]+box[3] > 1+1e-9 or not color(rect['color'])):
            raise ValueError('CHART_RECT_BOUNDS_OR_COLOR')
    return data


def validate_bar_series(data):
    """Explicit bounded dense vertical bars; legacy v1 limits are unchanged."""
    if set(data)!={'version','kind','baseline','bars'} or data['version']!=2 or data['kind']!='vertical_bars':
        raise ValueError('BAR_SERIES_SCHEMA')
    baseline=data['baseline'];bars=data['bars']
    if not number(baseline) or not 0<baseline<=1 or not isinstance(bars,list) or not 12<=len(bars)<=512:
        raise ValueError('BAR_SERIES_COUNT_OR_BASELINE')
    previous=-1;colors=set()
    for bar in bars:
        if not isinstance(bar,dict) or set(bar)!={'x','width','top','color'}:raise ValueError('BAR_SERIES_BAR_SCHEMA')
        x,width,top=bar['x'],bar['width'],bar['top'];color=bar['color']
        if (not all(number(v) for v in (x,width,top)) or not 0<=x<1 or not 0<width<=.1
            or x+width>1+1e-9 or not 0<=top<baseline or x<previous-1e-9):
            raise ValueError('BAR_SERIES_ORDER_OR_GEOMETRY')
        if not isinstance(color,str) or not re.fullmatch(r'#[0-9a-fA-F]{6}',color):raise ValueError('BAR_SERIES_COLOR')
        colors.add(color.lower());previous=x+width
    if len(colors)>4:raise ValueError('BAR_SERIES_PALETTE')
    return data


def validate_grid_underlay(data):
    """Retained thin neutral grid, not an escape hatch for arbitrary art."""
    validate_chart(data)
    if data['version'] != 1 or data['rects'] or not 1 <= len(data['polylines']) <= 12:
        raise ValueError('CHART_GRID_SCHEMA')
    for line in data['polylines']:
        points = line['points']
        rgb = tuple(int(line['color'][i:i+2], 16) for i in (1, 3, 5))
        if (len(points) != 2 or points[0] == points[1]
            or not (points[0][0] == points[1][0] or points[0][1] == points[1][1])
            or len(set(rgb)) != 1 or not 128 <= rgb[0] <= 250 or line['width'] > 1.25):
            raise ValueError('CHART_GRID_NOT_NEUTRAL_AXIS_LINE')
    return data


def chart_jsx(data, width, height):
    """Compile exact declared control points; no interpolation beyond segments."""
    validate_chart(data)
    dump = lambda v: json.dumps(v, separators=(',', ':'), allow_nan=False)
    shapes = []
    if data['version']==2:
        for i,bar in enumerate(data['bars']):
            box=[bar['x']*width,bar['top']*height,bar['width']*width,(data['baseline']-bar['top'])*height]
            shapes.append('<__UniUIChartRect key={' + dump('bar'+str(i)) + '}'
                + ''.join(' '+k+'={'+dump(v)+'}' for k,v in zip(('x','y','width','height'),box))
                + ' fill={' + dump(bar['color']) + '} />')
        return ('<__UniUIChartSvg width={' + dump(width) + '} height={' + dump(height)
            + '} viewBox={' + dump(f'0 0 {width} {height}') + '}>' + ''.join(shapes) + '</__UniUIChartSvg>')
    for i, line in enumerate(data['polylines']):
        pts = ' '.join(f'{x*width:.6f},{y*height:.6f}' for x, y in line['points'])
        shapes.append('<__UniUIChartPolyline key={' + dump('p'+str(i))
            + '} points={' + dump(pts) + '} fill="none" stroke={' + dump(line['color'])
            + '} strokeWidth={' + dump(line['width']) + '} />')
    for i, rect in enumerate(data['rects']):
        x, y, w, h = rect['box']
        shapes.append('<__UniUIChartRect key={' + dump('r'+str(i)) + '}'
            + ''.join(' '+k+'={'+dump(v)+'}' for k, v in
                      [('x',x*width),('y',y*height),('width',w*width),('height',h*height)])
            + ' fill={' + dump(rect['color']) + '} />')
    return ('<__UniUIChartSvg width={' + dump(width) + '} height={' + dump(height)
            + '} viewBox={' + dump(f'0 0 {width} {height}') + '}>' + ''.join(shapes) + '</__UniUIChartSvg>')
