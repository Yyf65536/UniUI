"""Source-reviewed overlay ownership, preserving all strict overlap checks.

A foreground notice may own context over a larger editable background. The
review fixes this before generation; models cannot invent or expand ownership.
"""
from viewport_v4.topology import adapt as base_adapt,validate
from viewport_v2.dsl import digest
from copy import deepcopy

def adapt(pre,review):
    # A mixture of rounded old boxes and newly transformed native boundaries
    # creates fictitious overlap at shared edges. Recompute all cores from the
    # same authoritative native coordinates; do not increase a tolerance.
    pre=deepcopy(pre)
    sx=pre['canvas'][0]/pre['native_size'][0];sy=pre['canvas'][1]/pre['native_size'][1]
    for g in pre['groups']:
        b=g.get('native_core_box',g['native_box'])
        g['native_core_box']=list(b);g['core_box']=[b[0]*sx,b[1]*sy,b[2]*sx,b[3]*sy]
        g['box']=list(g['core_box'])
    result=base_adapt(pre,review)
    table={g['id']:g for g in result['groups']};layers={l['node']['id']:l for l in result['topology']['layers']}
    for spec in review.get('layer_context',[]):
        assert spec['evidence'] and review['source_only'] and review['reference_sha256'],'UNBOUND_SOURCE_CONTEXT'
        gid=spec['id'];assert gid in layers,'CONTEXT_REQUIRES_TYPED_LAYER'
        assert ('native_box' in spec)!=('canonical_box' in spec),'ONE_COORDINATE_SYSTEM_REQUIRED'
        if 'native_box' in spec:
            b=spec['native_box'];box=[b[0]*sx,b[1]*sy,b[2]*sx,b[3]*sy]
        else:box=list(spec['canonical_box'])
        group=table[gid];core=group['core_box']
        assert core[0]>=box[0] and core[1]>=box[1] and core[2]<=box[2] and core[3]<=box[3],'CORE_NOT_CONTAINED'
        group['box']=box;layers[gid]['node']['box']=box
        sx=result['canvas'][0]/pre['native_size'][0];sy=result['canvas'][1]/pre['native_size'][1]
        group['native_box']=[box[0]/sx,box[1]/sy,box[2]/sx,box[3]/sy]
        group['region_rule']='explicit source-reviewed overlay context; core evidence retained'
    result['topology']['review_sha256']=digest(review)
    validate(result['topology'],result['groups'],result['canvas'])
    assert {g['id'] for g in result['groups']}=={g['id'] for g in pre['groups']}
    return result
