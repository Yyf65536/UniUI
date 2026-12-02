"""Route source-only page observations into existing UniUI group ownership.

No output/metric-based page, observation or endpoint selection. Existing text is
matched globally before considering new content, avoiding duplication across
overlapping groups. Ambiguous/out-of-bounds observations remain unapplied.
"""
from copy import deepcopy
from .source_witness import box,normal,colocated,nearby_occurrence,intersection


def stripe_specs(width,height):
    middle=height//2;result=[]
    for i,(top,bottom) in enumerate(((0,middle),(middle,height))):
        a=max(0,top-16);b=min(height,bottom+16)
        result.append({'id':i,'crop':[0,a,width,b],'core':[top,bottom],'size':[width,b-a]})
    return result


def merge_stripes(observations,specs):
    result=[];ignored=[]
    for data,spec in zip(observations,specs):
        if data is None:continue
        for item in data['texts']:
            item=deepcopy(item);item['id']=f"s{spec['id']}_{item['id']}";item['box'][1]+=spec['crop'][1]
            cy=item['box'][1]+item['box'][3]/2
            if not spec['core'][0]<=cy<spec['core'][1]:ignored.append({'id':item['id'],'reason':'context_owned_by_other_stripe'});continue
            result.append(item)
    return sorted(result,key=lambda i:(i['box'][1],i['box'][0],i['id'])),ignored


def route_observations(dsl,items):
    groups=dsl['children'];assigned={g['id']:{'texts':[]} for g in groups};events=[];original=[]
    for g in groups:
        for n in g['children']:
            if not isinstance(n.get('properties',{}).get('text'),str):continue
            n=deepcopy(n);n['style']['offset']=[a+b for a,b in zip(n['style']['offset'],g['style']['offset'])]
            original.append((g,n))
    for item in items:
        b=item['box'];matches=[(g,n) for g,n in original if normal(n['properties']['text'])==normal(item['text'])
            and (colocated(box(n),b) or nearby_occurrence(n,item))]
        if matches:
            g,_=min(matches,key=lambda gn:(box(gn[1])[0]+box(gn[1])[2]/2-b[0]-b[2]/2)**2+
                (box(gn[1])[1]+box(gn[1])[3]/2-b[1]-b[3]/2)**2)
            candidates=[g]
        else:
            candidates=[]
            for g in groups:
                s=g['style'];x,y=s['offset'];w,h=s['width'],s['height']
                if b[0]>=x-2 and b[1]>=y-2 and b[0]+b[2]<=x+w+2 and b[1]+b[3]<=y+h+2:candidates.append(g)
            candidates.sort(key=lambda g:(g.get('properties',{}).get('grouping_layer')!='overlay',
                -intersection([*g['style']['offset'],g['style']['width'],g['style']['height']],b)/(b[2]*b[3]),
                g['style']['width']*g['style']['height'],g['id']))
        if not candidates:events.append({'witness':item['id'],'action':'no_complete_source_owner'});continue
        g=candidates[0];local=deepcopy(item);local['box'][0]-=g['style']['offset'][0];local['box'][1]-=g['style']['offset'][1]
        x,y,w,h=local['box']
        if x<-2 or y<-2 or x+w>g['style']['width']+2 or y+h>g['style']['height']+2:
            events.append({'witness':item['id'],'action':'existing_match_outside_group_no_addition','group':g['id']});continue
        assigned[g['id']]['texts'].append(local)
        events.append({'witness':item['id'],'action':'route_existing_occurrence' if matches else 'route_new_source_occurrence','group':g['id']})
    return assigned,events
