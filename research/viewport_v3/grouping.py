"""Source-only preflight. Preserve cores; never use expanded crops as cores.

The old non-overlapping band layout domain and per-request 12-group budget stay
unchanged. Multi-batch plans are proposals, not automatic extra API requests.
"""
from copy import deepcopy
import math
from viewport_v2.regions import layout_regions
from .errors import issue, pointer


def preflight(position, expanded, final, native_size, canvas, max_groups=12):
    errors=[]; provenance=[]; groups=[]
    if type(max_groups) is not int or max_groups<1:
        raise ValueError('max_groups must be a positive integer')
    if (len(native_size)!=2 or len(canvas)!=2 or
        not all(type(v) in (int,float) and math.isfinite(v) and v>0 for v in [*native_size,*canvas])):
        return {'valid':False,'issues':[issue('grouping','CANVAS','','positive finite dimensions',[native_size,canvas])], 'groups':[], 'provenance':[], 'batch_plan':[], 'request_ready':False}
    lookup={}
    for label,rows in [('position',position),('expanded',expanded),('final',final)]:
        table={}
        if not isinstance(rows,list) or not rows:
            errors.append(issue('grouping','GROUPS',pointer([label]),'nonempty array',type(rows).__name__))
            continue
        for i,g in enumerate(rows):
            path=pointer([label,i])
            if not isinstance(g,dict):
                errors.append(issue('grouping','GROUP_OBJECT',path,'object',g));continue
            name=g.get('name');box=g.get('boundingBox')
            if not isinstance(name,str) or not name.strip():
                errors.append(issue('grouping','GROUP_NAME',path+'/name','nonempty unique string',name));continue
            if name in table:errors.append(issue('grouping','AMBIGUOUS_GROUP_IDENTITY',path+'/name','unique name for provenance matching',name))
            table[name]=g
            keys=('x1','y1','x2','y2')
            if not isinstance(box,dict) or not all(k in box and type(box[k]) in (int,float) and math.isfinite(box[k]) for k in keys):
                errors.append(issue('grouping','GROUP_FINITE',path+'/boundingBox','four finite numbers',repr(box)));continue
            x1,y1,x2,y2=(box[k] for k in keys)
            if not (0<=x1<x2<=native_size[0] and 0<=y1<y2<=native_size[1]):
                errors.append(issue('grouping','GROUP_BOUNDS',path+'/boundingBox',{'native_size':native_size},box))
        lookup[label]=table
    if errors:
        return {'valid':False,'issues':errors,'groups':[],'provenance':[], 'batch_plan':[], 'request_ready':False}
    sx,sy=canvas[0]/native_size[0],canvas[1]/native_size[1]
    for i,g in enumerate(final):
        name=g['name'];raw=lookup['position'].get(name);exp=lookup['expanded'].get(name)
        # A reviewed/added final group must never be replaced by an earlier guess.
        restore = raw is not None and exp is not None and g['boundingBox']==exp['boundingBox']
        core=raw['boundingBox'] if restore else g['boundingBox']
        b=[core[k] for k in ('x1','y1','x2','y2')];ident=f'g{i+1:02d}'
        groups.append({'id':ident,'name':name,'description':g.get('explanation',''),
                       'native_box':b,'box':[round(b[0]*sx,4),round(b[1]*sy,4),round(b[2]*sx,4),round(b[3]*sy,4)]})
        provenance.append({'id':ident,'final_index':i,'name':name,
            'core_source':'position' if restore else 'reviewed_final',
            'native_core_box':b,'expanded_box':deepcopy(exp['boundingBox']) if exp else None,
            'final_box':deepcopy(g['boundingBox']), 'geometry_restored':restore and core!=g['boundingBox']})
    groups.sort(key=lambda g:(g['box'][1],g['box'][0]))
    bands=[]
    for g in groups:
        y1,y2=g['box'][1],g['box'][3]
        band=next((b for b in bands if abs(b['top']-y1)<3 and abs(b['bottom']-y2)<3),None)
        if band:
            band['groups'].append(g);band['top']=min(band['top'],y1);band['bottom']=max(band['bottom'],y2)
        else:bands.append({'top':y1,'bottom':y2,'groups':[g]})
    bands.sort(key=lambda b:b['top'])
    for i,band in enumerate(bands):
        for prior in bands[:i]:
            if band['top']<prior['bottom']:
                errors.append(issue('grouping','OVERLAPPING_CORE_BANDS_UNSUPPORTED','/groups',
                    'disjoint vertical bands',{'earlier':[g['id'] for g in prior['groups']],
                    'later':[g['id'] for g in band['groups']],
                    'vertical_overlap':min(band['bottom'],prior['bottom'])-band['top']},
                    repair='review source boundaries or explicitly model sidebar/overlay; no automatic clipping'))
        row=sorted(band['groups'],key=lambda g:g['box'][0])
        for j,g in enumerate(row):
            for previous in row[:j]:
                if g['box'][0]<previous['box'][2]:
                    errors.append(issue('grouping','OVERLAPPING_CORES_UNSUPPORTED',pointer(['groups',g['id'],'box']),
                        'disjoint horizontal cores',{'left':previous['id'],'right':g['id'],
                        'horizontal_overlap':min(g['box'][2],previous['box'][2])-g['box'][0]}))
    regions=[]
    if not errors:
        try: regions=layout_regions(groups,native_size,canvas)
        except ValueError as exc: errors.append(issue('grouping','LEGACY_LAYOUT_GATE','/groups','original layout constraints',str(exc)))
    batches=[{'batch':i//max_groups+1,'group_ids':[g['id'] for g in groups[i:i+max_groups]]}
             for i in range(0,len(groups),max_groups)]
    return {'valid':not errors,'issues':errors,'groups':regions if not errors else groups,
            'canvas':list(canvas),'native_size':list(native_size),
            'provenance':provenance,'batch_plan':batches,'per_request_group_cap':max_groups,
            'request_ready':not errors and len(batches)==1,
            'budget_status':'single_batch' if len(batches)==1 else 'requires_explicit_multibatch_budget',
            'score_consulted':False}
