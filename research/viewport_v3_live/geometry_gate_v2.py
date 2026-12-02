"""Text ranges close the blind spot where short Text boxes hide wrapped glyphs."""
from .geometry_gate import gate as boxes_gate

def gate(unified,render,tolerance=1):
    result=boxes_gate(unified,render,tolerance);nodes={};regions={}
    for i,c in enumerate(unified['components']):
        regions[c['id']]=c['box']
        def visit(n,path):
            nodes[n['id']]={'path':path,'group':c['id']}
            for j,child in enumerate(n.get('children',[])):visit(child,path+f'/children/{j}')
        visit(c['root'],f'/components/{i}/root')
    for fragment in render['diagnostics']['dslTextFragments']:
        if fragment['id'] not in nodes:continue
        owner=nodes[fragment['id']];region=regions[owner['group']]
        for line in fragment['lineBoxes']:
            if any([line[0]<region[0]-tolerance,line[1]<region[1]-tolerance,line[2]>region[2]+tolerance,line[3]>region[3]+tolerance]):
                result['issues'].append(dict(stage='text_layout',code='GLYPH_OUTSIDE_OWNERSHIP',node=fragment['id'],**owner,
                    actual_line_box=line,expected_region=region,text=fragment['text']))
            for clip in fragment['clips']:
                b=clip['box'];x=clip['overflowX']!='visible' and (line[0]<b[0]-tolerance or line[2]>b[2]+tolerance)
                y=clip['overflowY']!='visible' and (line[1]<b[1]-tolerance or line[3]>b[3]+tolerance)
                if x or y:result['issues'].append(dict(stage='text_layout',code='GLYPH_CLIPPED',node=fragment['id'],**owner,
                    actual_line_box=line,clip=clip,text=fragment['text']))
    result['geometry_check_passed']=not result['issues'];result['includes_actual_text_ranges']=True
    return result
