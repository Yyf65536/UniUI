"""Remove excess blank reservation from a source-bound text-only wrapper.

The text, its box, every asset, action and hierarchy are immutable. This is a
new versioned repair, not a relaxation of ownership or the old spacing method.
"""
import math
from copy import deepcopy
from .text_alignment import compare


def repair(local, entry, rendered, gate):
    out=deepcopy(local);changes=[]
    geometry={x['id']:x['box'] for x in rendered['diagnostics']['dslGeometry']}
    rows=compare(entry,rendered)['rows']
    bindings={}
    for row in rows:
        if row['status']=='matched' and len(row['nodes'])==1:
            bindings.setdefault(row['nodes'][0],[]).append(row)
    issues=gate['issues']
    def ids(node):
        return {node['id']}|set().union(*(ids(c) for c in node.get('children',[])))
    def walk(parent,gid):
        kids=parent.get('children',[])
        axis=parent.get('layout') if parent['kind']=='button' else parent['kind']
        for index,node in enumerate(kids):
            style=node.get('style',{});children=node.get('children',[])
            # Only a transparent, noninteractive one-text column with fixed
            # blank vertical reservation, never an image/input/button/root.
            eligible=(axis=='column' and node['kind']=='column' and len(children)==1
                and children[0]['kind']=='text' and type(style.get('height')) in (int,float)
                and style.get('justifyContent')=='flex-end'
                and set(style)<={'height','alignItems','justifyContent','width'}
                and node['id'] in geometry and children[0]['id'] in geometry)
            if eligible:
                child=children[0];bound=bindings.get(child['id'],[])
                following=set().union(*(ids(c) for c in kids[index+1:]))
                relevant=[e for e in issues if e.get('group')==gid and e.get('node') in following
                          and e.get('code') in ('NODE_OUTSIDE_OWNERSHIP','GLYPH_OUTSIDE_OWNERSHIP')]
                over=[]
                for error in relevant:
                    b=error.get('actual_box',error.get('actual_line_box'));region=error['expected_region']
                    if b[3]>region[3]+1 and b[0]>=region[0]-1 and b[2]<=region[2]+1:
                        over.append(b[3]-region[3])
                if over and len(bound)==1:
                    delta=math.ceil(max(over)*4)/4+.25
                    source=bound[0]['source_box'];actual=bound[0]['actual_box']
                    source_up=(actual[1]+actual[3]-source[1]-source[3])/2
                    cb=geometry[child['id']];child_h=cb[3]-cb[1]
                    # Require positive source evidence in the same direction,
                    # enough actual blank space, and no growth/shrink of text.
                    if delta<=source_up and style['height']-delta>=child_h:
                        before=style['height'];style['height']=before-delta
                        changes.append({'group':gid,'node':node['id'],'field':'height',
                            'before':before,'after':style['height'],'measured_child_height':child_h,
                            'source_ocr_id':bound[0]['source_ocr_id'],'source_supported_upward_px':source_up,
                            'downstream_bottom_overflow_px':max(over),
                            'reason':'excess blank wrapper track; preserve child/style and reduce only needed bottom overflow'})
            walk(node,gid)
    for item in out['locals']:walk(item['root'],item['group_id'])
    restored=deepcopy(out)
    def undo(node):
        for x in changes:
            if x['node']==node['id']:node['style'][x['field']]=x['before']
        for child in node.get('children',[]):undo(child)
    for item in restored['locals']:undo(item['root'])
    assert restored==local
    return out,{'changes':changes,'leaf_styles_content_actions_artwork_hierarchy_unchanged':True,
        'selection':'one source-supported analytic reduction, no score search',
        'ownership_tolerance_unchanged':True}


def run():
    from .replay import OUT
    from viewport_v4.common import read,save,sha,now
    from viewport_v6.pipeline import emit_checked
    source=OUT/'corrected-composition-6-glm-page2/source-gutters'
    dest=OUT/'blank-track-replay-7-glm-page2';dest.mkdir(exist_ok=False)
    entry=read(OUT/'SOURCES.revision2.json')['2']
    local=read(source/'local.json');rendered=read(source/'render/GeneratedScreen.json')
    revised,proof=repair(local,entry,rendered,read(source/'STRONG_GATE.json'))
    save(dest/'PROTOCOL.json',{'created':now(),'new_api_calls':0,'hybrid_diagnostic_not_first_generation':True,
        'source':str(source),'source_sha256':sha(source/'local.json'),
        'repair':'source_blank_tracks','code_sha256':sha(__file__),
        'no_leaf_style_or_asset_changes':True,'same_ownership_tolerance':True})
    save(dest/'REPAIR.json',proof)
    result=emit_checked(dest/'rendered',read(source/'shallow.json'),revised,entry['preflight'])
    save(dest/'RESULT.json',{'geometry':result,'positions':compare(entry,read(dest/'rendered/render/GeneratedScreen.json')),
                           'visual_acceptance':None,'first_generation':False,'new_api_calls':0})
    print('blank track changes',len(proof['changes']),'geometry',result['geometry_check_passed'],flush=True)


if __name__=='__main__':run()
