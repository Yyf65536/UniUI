"""Replay every available V7/V8 terminal rendered page; no paid requests."""
from pathlib import Path
from viewport_v4.common import ROOT, read, save, sha, now
from viewport_v4.contracts import check_local
from viewport_v6.pipeline import emit_checked
from .replay import OUT
from .source_tracks import repair
from .text_alignment import compare


def run():
    dest = OUT / 'source-tracks-regression-1'; dest.mkdir(exist_ok=False)
    candidates = []
    old_sources = read(ROOT / 'outputs/viewport-v5-layout-crossmodel-20261105/SOURCES.json')
    for model, run in [('glm-5.3-flash', 'viewport-v7-glm-continuation-1-20261105'),
                       ('deepseek-v4.1-flash', 'viewport-v7-deepseek-continuation-1-20261105')]:
        base = ROOT / 'outputs' / run / model
        for p in sorted(base.glob('page-*/RESULT.json')):
            row=read(p)
            if row.get('final_folder'):
                candidates.append((run, model, p.parent.name.removeprefix('page-'), Path(row['final_folder']), old_sources))
    for run, model in [('openai-development-1','gpt-5.6-terra'),
                       ('legacy-development-2-glm-5.3-flash','glm-5.3-flash')]:
        base=OUT/run;sources=read(base/'SOURCES.json')
        for p in sorted(base.glob('page-*/RESULT.json')):
            row=read(p)
            if row.get('final_folder'):
                candidates.append((run,model,row['page'],Path(row['final_folder']),sources))
    save(dest/'PROTOCOL.json',{'created':now(),'new_api_calls':0,'candidate_count':len(candidates),
        'selection':'all terminal rendered pages available from listed V7/V8 runs; no score filter',
        'inputs_use_each_runs_source_revision':True,'old_scores_unchanged':True,
        'scope':'development replay, not formal20 or fresh generation','method':'one source-gutter solution then strict gate; failures retained',
        'code_sha256':sha(ROOT/'research/viewport_v8/source_tracks.py')})
    rows=[]
    for index,(run,model,page,src,sources) in enumerate(candidates):
        entry=sources[page];sh=read(src/'shallow.json');local=read(src/'local.json')
        rendered=read(src/'render/GeneratedScreen.json');before=compare(entry,rendered)
        revised,proof=repair(sh,local,entry,rendered['diagnostics'])
        target=dest/f'{index:02d}-{model}-{page}';target.mkdir()
        binding={str(p):sha(p) for p in [src/'shallow.json',src/'local.json',src/'render/GeneratedScreen.json']}
        save(target/'INPUT_BINDING.json',binding);save(target/'REPAIR.json',proof)
        canonical=check_local(revised,sh,entry['preflight']['groups']);assert canonical['valid'],canonical['issues']
        result=read(src/'STRONG_GATE.json');final=src
        if proof['changes']:
            final=target/'rendered';result=emit_checked(final,sh,revised,entry['preflight'])
        after=compare(entry,read(final/'render/GeneratedScreen.json'))
        assert all(sha(p)==h for p,h in binding.items())
        row={'run':run,'model':model,'page':page,'original_folder':str(src),'final_folder':str(final),
             'changed_groups':sorted({x['group'] for x in proof['changes']}),'before':before,'after':after,
             'geometry_before':read(src/'STRONG_GATE.json')['geometry_check_passed'],
             'geometry_after':result['geometry_check_passed'],'issues_after':result['issues'],
             'history_unchanged':True,'visual_review':'not individually reviewed; no visual acceptance claim'}
        rows.append(row);save(target/'RESULT.json',row)
        save(dest/'PROGRESS.json',{'completed':len(rows),'total':len(candidates)})
        print(model,page,'changed',row['changed_groups'],'geometry',row['geometry_before'],row['geometry_after'],
              'text positions',before['position_pass_count'],after['position_pass_count'],flush=True)
    save(dest/'SUMMARY.json',{'new_api_calls':0,'rows':rows,'models_not_pooled':True})


if __name__=='__main__':run()
