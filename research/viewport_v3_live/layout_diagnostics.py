"""Map rendered geometry back to canonical DSL pointers. Diagnostics, no fixes."""
import json
from pathlib import Path

def analyze(unified,render,tolerance=1):
    geometry={n['id']:n for n in render['diagnostics']['dslGeometry']}
    errors=[];regions=[];w,h=unified['canvas']
    for i,c in enumerate(unified['components']):
        gid=c['id'];expected=c['box'];actual=geometry[gid]['box']
        extra=(actual[3]-actual[1])-(expected[3]-expected[1])
        drift=[actual[j]-expected[j] for j in (0,1)]
        regions.append({'group':gid,'expected_box':expected,'actual_box':actual,'height_overrun':extra,'origin_drift':drift})
        if extra>tolerance:
            errors.append({'stage':'layout','code':'REGION_HEIGHT_OVERRUN','path':f'/components/{i}/root','group':gid,
                'expected_height':expected[3]-expected[1],'actual_height':actual[3]-actual[1],
                'mechanism':'local intrinsic content exceeds ownership height; compiler minHeight permits band expansion'})
        if any(abs(v)>tolerance for v in drift):
            errors.append({'stage':'composition','code':'REGION_POSITION_DRIFT','path':f'/components/{i}/box','group':gid,
                'expected':expected,'actual':actual,'mechanism':'flow layout may accumulate earlier band expansion'})
        def visit(n,path):
            observed=geometry.get(n['id'])
            if not observed:
                errors.append({'stage':'render','code':'MISSING_DSL_NODE','path':path,'node':n['id']});return
            box=observed['box']
            if box[0]<-tolerance or box[1]<-tolerance or box[2]>w+tolerance or box[3]>h+tolerance:
                errors.append({'stage':'layout','code':'NODE_OUTSIDE_VIEWPORT','path':path,'node':n['id'],'group':gid,'box':box,'viewport':[w,h]})
            for j,child in enumerate(n.get('children',[])):visit(child,path+f'/children/{j}')
        visit(c['root'],f'/components/{i}/root')
    return {'geometry_check_passed':not errors,'regions':regions,'issues':errors,
        'tolerance_pixels':tolerance,'content_modified':False,
        'scope':'runtime structural geometry diagnostics, not image quality or business behavior acceptance'}

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('dsl',type=Path);p.add_argument('render',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    if a.output.exists():raise RuntimeError('PRESERVE_DIAGNOSTICS')
    result=analyze(json.loads(a.dsl.read_text()),json.loads(a.render.read_text()))
    a.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
