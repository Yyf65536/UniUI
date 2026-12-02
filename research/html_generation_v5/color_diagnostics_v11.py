"""Source-flat color anchors for model-mediated generation correction.

Read-only: no generated pixels, styles or trees are changed. The same source
plane sampler and fixed thresholds apply to DSL and Direct previews.
"""
from collections import Counter
from pathlib import Path
import numpy as np
import subprocess
from PIL import Image
from scipy.optimize import linear_sum_assignment
from viewport_v4.common import sha,read
from .dom_diagnostics_v7 import diagnostics as previous
from paper_source_rectangles_v1 import observe


def flat_fill_errors(case,screenshot):
    source=np.asarray(Image.open(case['entry']['receipt']['reference']).convert('RGB')).astype(np.int16)
    preview=np.asarray(Image.open(screenshot).convert('RGB')).astype(np.int16)
    assert source.shape==preview.shape
    height,width=source.shape[:2];result={}
    for group in case['entry']['preflight']['groups']:
        frame=group['box'];records=[]
        for rectangle in case['source_rectangles']:
            if rectangle['flat_color_fraction']<.25:continue
            box=rectangle['box'];left=max(2,int(np.ceil(max(box[0],frame[0]))));top=max(2,int(np.ceil(max(box[1],frame[1]))))
            right=min(width-2,int(np.floor(min(box[2],frame[2]))));bottom=min(height-2,int(np.floor(min(box[3],frame[3]))))
            if right-left<24 or bottom-top<12 or (right-left)*(bottom-top)<800:continue
            color=rectangle['color'];rgb=np.array([int(color[i:i+2],16) for i in (1,3,5)])
            good=[];bad=[];observed=Counter()
            # Fixed, sparse probes inside source-observed surfaces. Requiring
            # a uniform5x5 source neighborhood excludes glyphs and borders.
            for y in np.unique(np.linspace(top+2,bottom-3,21).astype(int)):
                for x in np.unique(np.linspace(left+2,right-3,21).astype(int)):
                    if np.max(np.abs(source[y-2:y+3,x-2:x+3]-rgb))>2:continue
                    good.append([int(x),int(y)])
                    value=np.median(preview[y-2:y+3,x-2:x+3].reshape(-1,3),axis=0)
                    if np.max(np.abs(value-rgb))>=8:
                        bad.append([int(x),int(y)])
                        observed['#'+''.join(f'{int(v):02x}' for v in value)]+=1
            if len(good)<12 or len(bad)/len(good)<.35:continue
            indices=np.unique(np.linspace(0,len(bad)-1,min(6,len(bad))).astype(int))
            records.append(dict(kind='source_flat_fill',source_plane_xyxy=box,
                source_plane_inside_group_xyxy=[left,top,right,bottom],source_color=color,
                verified_source_blank_probes=len(good),mismatched_probes=len(bad),mismatch_fraction=len(bad)/len(good),
                preview_colors=[dict(color=c,count=n) for c,n in observed.most_common(3)],
                source_blank_points=[bad[i] for i in indices],
                affected_area_estimate=(right-left)*(bottom-top)*len(bad)/441,
                guidance='These points are inside uniform source background, including white surfaces. Restore the visible plane color and bounds in the generated layout. Inspect root/container fills and child offsets. Keep text, cards and controls on top; the entire plane rectangle is not uniformly blank. Do not paint over source content.'))
        result[group['id']]=sorted(records,key=lambda r:-r['affected_area_estimate'])[:4]
    return result


def precise_surface_errors(case,screenshot):
    observed=observe(Image.open(screenshot).convert('RGB'));result={}
    for group in case['entry']['preflight']['groups']:
        frame=group['box']
        def inside(rect):
            b=rect['box'];cx=(b[0]+b[2])/2;cy=(b[1]+b[3])/2
            return rect['color']!='#ffffff' and rect['flat_color_fraction']>=.8 and b[2]-b[0]>=20 and b[3]-b[1]>=8 and frame[0]<=cx<frame[2] and frame[1]<=cy<frame[3]
        source=[r for r in case['source_rectangles'] if inside(r)];preview=[r for r in observed if inside(r)];records=[]
        for color in sorted({r['color'] for r in source}):
            left=[r['box'] for r in source if r['color']==color];right=[r['box'] for r in preview if r['color']==color]
            if not right:continue
            costs=np.full((len(left),len(right)),1e9)
            for i,a in enumerate(left):
                for j,b in enumerate(right):
                    if not all(.6<=(b[k+2]-b[k])/(a[k+2]-a[k])<=1.67 for k in (0,1)):continue
                    if max(abs((a[k]+a[k+2]-b[k]-b[k+2])/2) for k in (0,1))>max(40,.25*max(a[2]-a[0],a[3]-a[1])):continue
                    costs[i,j]=sum(abs(x-y) for x,y in zip(a,b))
            ii,jj=linear_sum_assignment(costs)
            for i,j in zip(ii,jj):
                if costs[i,j]>=1e9:continue
                a,b=left[i],right[j];error=max(abs(x-y) for x,y in zip(a,b))
                if error<=.75:continue
                records.append(dict(kind='precise_source_surface_boundary',color=color,source_xyxy=a,preview_xyxy=b,
                    preview_minus_source_xyxy=[y-x for x,y in zip(a,b)],max_edge_error=error,
                    source_area=(a[2]-a[0])*(a[3]-a[1]),
                    guidance='These are source-observed flat surface edges, including thin repeated card/header boundaries. Correct even a1px shared translation or size mismatch. Resolve a common ancestor offset first when repeated rows share the same error; retain the hierarchy and source card heights. Subtract the ownership origin without rounding away a fractional inset. Do not clip or position individual glyphs.'))
        result[group['id']]=sorted(records,key=lambda r:(-r['source_area']*r['max_edge_error'],r['source_xyxy'][1]))[:8]
    return result


def border_errors(case,screenshot,cache,node):
    output=cache/'DOM_BORDERS.json'
    if not output.exists():
        subprocess.run([node,str(Path(__file__).with_name('capture_borders_v11.cjs')),
            str(screenshot.parent.parent/'index.html'),str(output),*map(str,case['entry']['receipt']['canvas'])],check=True,timeout=90)
    preview=read(output)['rows'];pixels=np.asarray(Image.open(case['entry']['receipt']['reference']).convert('RGB')).astype(np.int16);result={}
    for group in case['entry']['preflight']['groups']:
        frame=group['box'];source=[]
        for r in case['source_rectangles']:
            a,b,c,d=map(int,r['box'])
            if r['color']=='#ffffff' or r['flat_color_fraction']>=.5 or c-a<20 or d-b<8:continue
            if not(frame[0]-1<=a<c<=frame[2]+1 and frame[1]-1<=b<d<=frame[3]+1):continue
            color=np.array(list(bytes.fromhex(r['color'][1:])));edges=(pixels[b,a:c],pixels[d-1,a:c],pixels[b:d,a],pixels[b:d,c-1])
            if min(float(np.mean(np.all(np.abs(e-color)<=2,axis=1))) for e in edges)<.94:continue
            source.append(r)
        records=[]
        for color in sorted({r['color'] for r in source}):
            left=[r for r in source if r['color']==color];right=[r for r in preview if r['group']==group['id'] and r['color']==color]
            if not right:continue
            costs=np.full((len(left),len(right)),1e9)
            for i,a in enumerate(left):
                for j,b in enumerate(right):
                    x,y=a['box'],b['box']
                    if all(.6<=(y[k+2]-y[k])/(x[k+2]-x[k])<=1.67 for k in (0,1)):
                        costs[i,j]=sum(abs(t-u) for t,u in zip(x,y))
            ii,jj=linear_sum_assignment(costs)
            for i,j in zip(ii,jj):
                a,b=left[i]['box'],right[j]['box'];error=max(abs(t-u) for t,u in zip(a,b))
                if costs[i,j]>=1e9 or error<=.1 or error>80:continue
                records.append(dict(kind='source_closed_border_boundary',color=color,source_xyxy=a,preview_xyxy=b,
                    preview_element=right[j]['label'],preview_ancestors=right[j]['ancestors'],
                    preview_minus_source_xyxy=[u-t for t,u in zip(a,b)],max_edge_error=error,
                    guidance='A closed source perimeter supports this exact outer rectangle on the viewport pixel grid. Even a0.5px CSS offset can rasterize a thin border on the wrong pixel. If all edges share a translation, adjust the common parent inset; preserve row heights, gaps and nested content. Subtract the potentially fractional ownership origin from the target viewport edge, and retain the resulting fractional local inset.'))
        result[group['id']]=sorted(records,key=lambda r:(-r['max_edge_error'],r['source_xyxy'][1]))[:8]
    return result,output


def diagnostics(case,screenshot,cache,node):
    result=previous(case,screenshot,cache,node)
    additions=flat_fill_errors(case,screenshot)
    boundaries=precise_surface_errors(case,screenshot)
    borders,border_output=border_errors(case,screenshot,cache,node)
    for gid,records in additions.items():result['groups'][gid]=borders[gid]+records+boundaries[gid]+result['groups'][gid]
    result.update(flat_fill_additions=additions,
        precise_surface_additions=boundaries,
        closed_border_additions=borders,
        closed_border_policy='At least94% matching source perimeter on each of4 edges, one-to-one CSS border matching by exact color and compatible dimensions,0.1px DOM edge threshold. Fractional ownership frames do not imply fractional source border positions. Same algorithm for both arms.',
        border_bindings={str(f):sha(f) for f in (border_output,Path(__file__).with_name('capture_borders_v11.cjs'))},
        flat_fill_bindings={str(f):sha(f) for f in (Path(__file__).resolve(),Path(screenshot),Path(case['entry']['receipt']['reference']))},
        flat_fill_policy='Identical source-plane sampling on both arms: source5x5 uniform within2 RGB levels, preview median channel error at least8, at least12 source probes and35% mismatched. At most4 planes per group. Used only as model feedback; no pixel/style rewriting and no SSIM/LPIPS selection.',
        precise_surface_policy='Same-color one-to-one assignment within the source-owned group, compatible rectangle dimensions, high flat-color support and a0.75px edge threshold. At most8 boundary records per group. No equality-of-counts requirement; no page-quality metric is used.')
    return result
