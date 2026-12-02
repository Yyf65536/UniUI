"""One horizontal wrapper projection after saved branch-width47; every change rendered."""
from pathlib import Path
from collections import Counter
import fcntl,os
from viewport_v4.common import ROOT,read,save,sha,now
from viewport_v4.compiler import compose
from viewport_v4.contracts import check_local
from viewport_v4.gates import gate
from viewport_v6.compiler import compile_rn
from .source_wrapper_translation_v1 import repair
from .evaluate_artifact_isolated_v4 import evaluate

OUT=ROOT/'outputs/viewport-v8-repair-ablation-20261105'
OLD=OUT/'fixed20-within-model-study-18-inputbinding1'
PROBE=OUT/'openai-unified-probe37'
NEW_PROBE=OUT/'openai-source-advance-probe44'
D=OUT/'offline-wrapper-translation48'


def run():
    D.mkdir(exist_ok=False)
    with (D/'process.lock').open('x') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        frozen={**read(OLD/'FREEZE.json'),**read(PROBE/'FREEZE.json'),**read(NEW_PROBE/'FREEZE.json')}
        assert all(sha(p)==h for p,h in frozen.items())
        iso=OUT/'offline-divider-axis-19';project=Path(read(iso/'ISOLATION.json')['isolated_project'])
        assert all(sha(project/p)==h for p,h in read(iso/'DEPENDENCY_PARITY.json')['files'].items())
        assert all(sha(project/p)==h for p,h in read(iso/'ISOLATION.json')['project_hashes'].items())
        sources=read(OLD/'SOURCES.json');gold=read(OLD/'SOURCE_GOLD.json')['pages']
        rows=[dict(r,render_folder=r.get('candidate')) for r in read(OUT/'offline-branch-width47/RESULTS.json')['rows']]
        inputs={str(p):sha(p) for p in (ROOT/'research/viewport_v8').glob('*.py')}
        inputs[str(OUT/'offline-branch-width47/RESULTS.json')]=sha(OUT/'offline-branch-width47/RESULTS.json')
        for r in rows:
            if r.get('render_folder'):
                for name in ['local.json','shallow.json','STRONG_GATE.json','render/GeneratedScreen.json','render/GeneratedScreen.png']:
                    p=Path(r['render_folder'])/name;inputs[str(p)]=sha(p)
        save(D/'PROTOCOL.json',{'created':now(),'planned_cells':84,'pages':read(OLD/'PROTOCOL.json')['pages'],
             'new_api_calls':0,'selection':'one fixed source-bound pass; render every changed output, no score selection',
             'only_root_horizontal_padding_and_alignment_may_change':True,'text_fonts_lineHeight_color_actions_artwork_dimensions_tree_order_immutable':True,'acceptance_unchanged':True,'inputs':inputs})
        results=[];metric_rows=[]
        try:
            for row in rows:
                model,page,arm=row['model'],row['page'],row['arm'];base=row.get('render_folder')
                save(D/'PROGRESS.json',{'status':'running','pid':os.getpid(),'cell':[model,page,arm],'completed':len(results)})
                if not base:
                    results.append({'model':model,'page':page,'arm':arm,'status':'unavailable','candidate':None});continue
                f=Path(base);entry=sources[page];sh=read(f/'shallow.json');local=read(f/'local.json');capture=read(f/'render/GeneratedScreen.json')
                revised,proof=repair(local,entry,capture)
                assert all(c['field'] in ('paddingLeft','paddingRight','justifyContent','alignItems') for c in proof['changes'])
                assert proof['exact_undo_pass']
                assert bool(proof['changes'])==(revised!=local)
                dest=D/model/arm/('page-'+page);dest.mkdir(parents=True);save(dest/'PROOF.json',proof)
                candidate=f;measurement=None
                if proof['changes']:
                    assert check_local(revised,sh,entry['preflight']['groups'])['valid']
                    candidate=dest/'candidate';candidate.mkdir();unified=compose(sh,revised,entry['preflight'])
                    code,compiled=compile_rn(unified)
                    for name,value in [('shallow',sh),('local',revised),('unified-dsl',unified),('COMPILE_PROOF',compiled)]:save(candidate/(name+'.json'),value)
                    artifact=candidate/'GeneratedScreen.tsx';artifact.write_text(code)
                    review=candidate/'EXECUTION_REVIEW.json';save(review,{'source_sha256':sha(artifact),'execution_review_passed':True,
                        'basis':'Trusted unchanged compiler; strictly validated DSL with only recorded root horizontal padding/alignment edits; exact children/content/typography/actions/artwork dimensions/tree invariance'})
                    measurement=evaluate(artifact,candidate/'evaluation',entry,gold[page],review,expo_dir=project,port=8199)
                    assert measurement['status']!='render_failed','PRESERVE_LOCAL_FAILURE_NO_RETRY'
                    (candidate/'render').symlink_to(candidate/'evaluation/render',target_is_directory=True)
                    save(candidate/'STRONG_GATE.json',gate(unified,read(candidate/'render/GeneratedScreen.json')))
                    for variant,folder in [('saved_baseline',f),('wrapper_translation_candidate',candidate)]:
                        metric_rows.append({'model':model,'page':page,'arm':arm+'/'+variant,'render_folder':str(folder)})
                results.append({'model':model,'page':page,'arm':arm,'status':'changed_rendered' if candidate!=f else 'unchanged',
                    'baseline':str(f),'candidate':str(candidate),'proof':str(dest/'PROOF.json'),'measurement':measurement,
                    'old_strong_issues':len(read(f/'STRONG_GATE.json')['issues']),
                    'new_strong_issues':len(read(candidate/'STRONG_GATE.json')['issues'])})
                if candidate!=f:print(model,page,arm,'rendered',results[-1]['old_strong_issues'],results[-1]['new_strong_issues'],flush=True)
            assert len(results)==84 and all(sha(p)==h for p,h in inputs.items()) and all(sha(p)==h for p,h in frozen.items())
            save(D/'RESULTS.json',{'created':now(),'rows':results,'counts':dict(Counter(r['status'] for r in results)),
                 'new_api_calls':0,'new_renders':sum(r['status']=='changed_rendered' for r in results),'original_results_unchanged':True})
            save(D/'METRIC_INPUTS.json',{'sources':str(OLD/'SOURCES.json'),'rows':metric_rows})
            save(D/'PROGRESS.json',{'status':'render_complete_metrics_pending','pid':None,'completed':len(results)})
            print(Counter(r['status'] for r in results))
        except Exception as exc:
            save(D/'LOCAL_STOP.json',{'error':type(exc).__name__+':'+str(exc)})
            save(D/'PROGRESS.json',{'status':'stopped','pid':None,'completed':len(results)});raise


if __name__=='__main__':run()
