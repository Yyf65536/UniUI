"""Locate measured flex capacity conflicts without modifying the DSL.

These are current-render arithmetic witnesses, not lower bounds over every
possible layout. A wrapped child's height may change after a width repair.
"""
import math


def diagnose(local, rendered, gate):
    geo={n['id']:n['box'] for n in rendered['diagnostics']['dslGeometry']}
    issues=gate['issues']; conflicts=[]; skipped=[]
    def num(value):return type(value) in (int,float) and math.isfinite(value) and value>=0
    def walk(node,gid,path):
        kids=node.get('children',[]);style=node.get('style',{})
        axis=node.get('layout') if node['kind']=='button' else node['kind']
        if kids and axis in ('row','column'):
            reason=None
            if style.get('flexWrap','nowrap')!='nowrap':reason='wrapped flow needs per-track measurement'
            elif node['id'] not in geo or any(c['id'] not in geo for c in kids):reason='missing measured node box'
            else:
                start,end=('Left','Right') if axis=='row' else ('Top','Bottom')
                dim=0 if axis=='row' else 1
                border=style.get('borderWidth',0)
                pads=[style.get('padding'+k,style.get('padding',0)) for k in (start,end)]
                gap=style.get('gap',0)
                margins=[[c.get('style',{}).get('margin'+k,0) for k in (start,end)] for c in kids]
                values=[border,gap,*pads,*[x for pair in margins for x in pair]]
                if not all(num(v) for v in values):reason='nonfinite/negative/unresolved spacing'
                else:
                    box=geo[node['id']]; extent=box[dim+2]-box[dim]
                    inner=extent-2*border-sum(pads)
                    sizes=[geo[c['id']][dim+2]-geo[c['id']][dim] for c in kids]
                    if not num(inner) or not all(num(s) for s in sizes):reason='invalid measured capacity'
                    else:
                        content=sum(sizes);outside=sum(sum(pair) for pair in margins)+gap*(len(kids)-1)
                        excess=content+outside-inner
                        if excess>1:
                            descendants=set()
                            def collect(n):
                                descendants.add(n['id'])
                                for c in n.get('children',[]):collect(c)
                            collect(node)
                            conflicts.append({'group':gid,'node':node['id'],'path':path,'axis':axis,
                                'measured_parent_extent':extent,'parent_padding':pads,'border_width':border,
                                'available_inner_extent':inner,'measured_children_extent_sum':content,
                                'child_external_margin_sum':sum(sum(pair) for pair in margins),
                                'gap_total':gap*(len(kids)-1),'current_required_extent':content+outside,
                                'excess_px':excess,
                                'classification':'current_child_footprints_exceed_inner_capacity' if content>inner+1 else 'external_spacing_exceeds_remaining_capacity',
                                'children':[{'node':c['id'],'kind':c['kind'],'extent':s,'margins':m} for c,s,m in zip(kids,sizes,margins)],
                                'related_original_issues':[e for e in issues if e.get('group')==gid and e.get('node') in descendants],
                                'interpretation':'Current measured footprints only; not proof of infeasibility after reflow or structural repair. No automatic spacing/font/content mutation.'})
            if reason:skipped.append({'group':gid,'node':node['id'],'reason':reason})
        for i,c in enumerate(kids):walk(c,gid,path+'/children/'+str(i))
    for i,g in enumerate(local['locals']):walk(g['root'],g['group_id'],f'/locals/{i}/root')
    return {'conflicts':conflicts,'skipped':skipped,'tolerance_px':1,
            'diagnostic_only':True,'current_measurements_not_global_infeasibility':True,'new_api_calls':0}
