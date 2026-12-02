"""Trace model-stage changes separately from deterministic final feedback."""
from collections import Counter,defaultdict
from pathlib import Path
from viewport_v4.common import read,save,sha


def audit(run,output):
    protocol=read(run/'PROTOCOL.json');cases=read(protocol['sources']);rows=[];failed=[]
    def nodes(value):
        result={}
        def walk(node):
            result[node['id']]=node
            for child in node.get('children',[]):walk(child)
        for group in value['locals']:walk(group['root'])
        return result
    for model in protocol['models']:
        for page in protocol['pages']:
            raw=run/model/'raw'/f'page-{page}'/'CONSTRAINTS.json';capture=raw.parent/'RESULT.json'
            if read(capture)['status']=='rendered':constraints=read(raw)
            else:
                assert not raw.exists()
                constraints=None
            for group in cases[page]['entry']['preflight']['groups']:
                gid=group['id'];folder=run/model/'groups'/page/'dsl'/gid
                first=read(folder/'FIRST.json');final=read(folder/'FINAL.json')
                if first['status']!='accepted' or final['status']!='accepted':
                    failed.append(dict(model=model,page=page,group=gid,first_status=first['status'],final_status=final['status'],reason=final.get('reason')))
                    continue
                if constraints is None:assert not final.get('correction_attempted')
                a,b=nodes(first['canonical']),nodes(final['canonical']);changed=[]
                for ident in sorted(a.keys()&b.keys()):
                    before,after=a[ident].get('style',{}),b[ident].get('style',{})
                    for field in sorted(before.keys()|after.keys()):
                        if before.get(field)!=after.get(field):
                            changed.append(dict(node=ident,kind=b[ident]['kind'],field=field,before=before.get(field),after=after.get(field)))
                rows.append(dict(model=model,page=page,group=gid,
                    ink_constraints=(sum(r.get('kind')=='source_glyph_ink_typography' for r in constraints['groups'][gid]) if constraints is not None else None),
                    correction_attempted=final.get('correction_attempted',False),correction_valid=final.get('correction_valid',False),
                    correction_error=final.get('correction_error'),guard_retained_first=final.get('visual_candidate_retained') is False,
                    canonical_changed=first['canonical']!=final['canonical'],matched_nodes=len(a.keys()&b.keys()),
                    nodes_removed_or_renamed=sorted(a.keys()-b.keys()),nodes_added_or_renamed=sorted(b.keys()-a.keys()),
                    style_changes_for_same_node_id=changed,
                    bindings={str(f):sha(f) for f in (folder/'FIRST.json',folder/'FINAL.json',raw if raw.exists() else capture)}))
    summaries={}
    for model in protocol['models']:
        subset=[r for r in rows if r['model']==model];counts=Counter(c['field'] for r in subset for c in r['style_changes_for_same_node_id'])
        summaries[model]=dict(groups=len(subset),groups_with_ink_evidence=sum((r['ink_constraints'] or 0)>0 for r in subset),groups_without_preview=sum(r['ink_constraints'] is None for r in subset),
            canonical_changed_before_fixed_feedback=sum(r['canonical_changed'] for r in subset),
            corrections_attempted=sum(r['correction_attempted'] for r in subset),
            corrections_structurally_valid=sum(r['correction_valid'] for r in subset),
            guard_retained_first=sum(r['guard_retained_first'] for r in subset),same_id_style_field_changes=dict(counts))
    assert len(rows)+len(failed)==sum(len(c['entry']['preflight']['groups']) for c in cases.values())*len(protocol['models'])
    save(output,dict(status='complete',run=str(run),summary=summaries,rows=rows,failed_groups=failed,
        stage='FIRST to selected FINAL, before deterministic final DSL feedback',
        limit='Counts cover operational DSL edits, not a causal visual gain claim. Only same-ID style differences are attributed by field; renamed/new nodes are separately retained. A corrected model response may change structure and text too. Image metrics remain in the stage-wise report.',
        builder=dict(path=str(Path(__file__).resolve()),sha256=sha(__file__))))
    print(summaries)


if __name__=='__main__':
    import sys
    audit(*(Path(p).resolve() for p in sys.argv[1:]))
