"""Fixed, score-blind offline arms for Terra58. No API client is constructed."""
import fcntl
import os
from pathlib import Path
from viewport_v4.common import read, save, sha, now
from viewport_v4.contracts import check_local
from viewport_v4.compiler import compose
from viewport_v4.gates import gate
from viewport_v6.compiler import compile_rn
from .terra_study58_v2 import N, OUT, MODEL, ARMS, verify
from .source_layout import repair as orientation
from .divider_axis import repair as divider
from .divider_partition import repair as partition
from .feedback_v6 import replay
from .feedback_v5 import protected
from .evaluate_artifact_isolated_v4 import evaluate


def measure(folder,entry,gold,review):
    artifact=folder/'GeneratedScreen.tsx'
    result=evaluate(artifact,folder/'evaluation',entry,gold,review,
                    expo_dir=OUT/'offline-divider-axis-19/isolated-expo',port=8199)
    if result['status']!='render_failed':
        (folder/'render').symlink_to(folder/'evaluation/render',target_is_directory=True)
    return result


def emit(folder,shallow,local,entry,gold):
    checked=check_local(local,shallow,entry['preflight']['groups']);assert checked['valid'],checked['issues']
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=False)
    unified=compose(shallow,local,entry['preflight']);code,proof=compile_rn(unified)
    for name,value in [('shallow',shallow),('local',local),('unified-dsl',unified),('COMPILE_PROOF',proof)]:save(folder/(name+'.json'),value)
    artifact=folder/'GeneratedScreen.tsx';artifact.write_text(code)
    review=folder/'EXECUTION_REVIEW.json'
    save(review,dict(source_sha256=sha(artifact),execution_review_passed=True,basis='Exact trusted compiler output of strictly validated DSL; no model-produced executable code'))
    result=measure(folder,entry,gold,review)
    assert result['status']!='render_failed','PRESERVE_LOCAL_TRANSFORM_RENDER_FAILURE'
    save(folder/'STRONG_GATE.json',gate(unified,read(folder/'render/GeneratedScreen.json')))
    return folder


def process_full(page,gen,entry,gold):
    source=Path(gen['folder']);artifact=source/'GeneratedScreen.tsx';review=source/'EXECUTION_REVIEW.json'
    assert compile_rn(compose(read(source/'shallow.json'),read(source/'local.json'),entry['preflight']))[0]==artifact.read_text()
    save(review,dict(source_sha256=sha(artifact),execution_review_passed=True,basis='Exact trusted compiler output; strict unchanged DSL validators'))
    measured=measure(source,entry,gold,review)
    if measured['status']=='render_failed':
        return [dict(arm=a,status='failed',error='INITIAL_RENDER_FAILED',render_folder=None,first_generation_evaluable=False if a=='full' else None) for a in ARMS if a!='direct_rn']
    save(source/'STRONG_GATE.json',gate(read(source/'unified-dsl.json'),read(source/'render/GeneratedScreen.json')))
    dest=N/'offline'/('page-'+page);dest.mkdir(parents=True)
    shallow,local=read(source/'shallow.json'),read(source/'local.json')
    s,l,p=orientation(shallow,local,entry);s,l,q=divider(s,l,entry);s,l,r=partition(s,l,entry)
    save(dest/'ORIENTATION_PROOF.json',dict(source=p,divider=q,partition=r))
    oriented=source
    if s!=shallow or l!=local:oriented=emit(dest/'oriented',s,l,entry,gold)
    outputs={};cache={}
    for arm in ['full','minus_orientation','minus_feedback','raw']:
        frame=oriented if arm in ('full','minus_feedback') else source
        if arm in ('full','minus_orientation'):
            key=(sha(frame/'shallow.json'),sha(frame/'local.json'))
            if key in cache:frame=cache[key]
            else:
                original=frame
                frame,_=replay(frame,dest/arm,entry,emit=lambda f,s,l,e:emit(f,s,l,e,gold))
                assert protected(read(original/'local.json'))==protected(read(frame/'local.json'))
                cache[key]=frame
        outputs[arm]=dict(arm=arm,status='success',render_folder=str(frame),
            first_generation_evaluable=gen['all_stages_first'] if arm=='full' else None,
            initial_full_generation_first=gen['all_stages_first'],structural_corrections=gen['structural_corrections'],
            geometry_pass=read(frame/'evaluation/RESULT.json')['geometry_pass'],
            anchor_pass=read(frame/'evaluation/RESULT.json')['anchor_gate_pass'])
    save(dest/'EXACT_ARM_BINDINGS.json',{a:{'folder':v['render_folder'],'local_sha256':sha(Path(v['render_folder'])/'local.json'),
        'shallow_sha256':sha(Path(v['render_folder'])/'shallow.json')} for a,v in outputs.items()})
    return list(outputs.values())


def run():
    with (N/'offline.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);verify()
        gen=read(N/'PROGRESS.json');sources=read(N/'SOURCES.json');gold=read(N/'SOURCE_GOLD.json')['pages']
        cells=read(N/'MATRIX.json');indexed={(r['page'],r['arm']):r for r in cells}
        done=[]; waiting=[]
        save(N/'OFFLINE_PROGRESS.json',dict(status='running',pid=os.getpid()))
        try:
            for row in gen['results']:
                page,arm=row['page'],row['arm'];receipt=N/arm/('page-'+page)/'OFFLINE_RESULT.json'
                if receipt.exists():
                    for result in read(receipt)['rows']:indexed[page,result['arm']].update(result)
                    done.append([page,arm]);continue
                if row['status'] in ('generation_failed','not_run'):
                    results=[dict(arm=a,status='failed' if row['status']=='generation_failed' else 'not_run',
                        error=row['error'],render_folder=None,first_generation_evaluable=False if row['status']=='generation_failed' and a in ('full','direct_rn') else None)
                        for a in ([arm] if arm=='direct_rn' else [a for a in ARMS if a!='direct_rn'])]
                elif arm=='full':results=process_full(page,row,sources[page],gold[page])
                else:
                    folder=Path(row['folder']);review=folder/'EXECUTION_REVIEW.json'
                    if not review.exists():waiting.append([page,arm]);continue
                    result=measure(folder,sources[page],gold[page],review);good=result['status']!='render_failed'
                    results=[dict(arm=arm,status='success' if good else 'failed',render_folder=str(folder) if good else None,
                        first_generation_evaluable=good and row['all_stages_first'],structural_corrections=row['structural_corrections'],
                        error=None if good else 'RENDER_OR_TYPECHECK_FAILED',geometry_pass=result.get('geometry_pass'),anchor_pass=result.get('anchor_gate_pass'))]
                save(receipt,dict(rows=results))
                for result in results:indexed[page,result['arm']].update(result)
                done.append([page,arm]);save(N/'MATRIX.json',cells)
                print('offline',page,arm,[(r['arm'],r['status']) for r in results],flush=True)
                save(N/'OFFLINE_PROGRESS.json',dict(status='running',pid=os.getpid(),done=done,waiting=waiting))
            verify();save(N/'MATRIX.json',cells)
            save(N/'METRIC_INPUTS.json',dict(sources=str(N/'SOURCES.json'),rows=cells))
            save(N/'OFFLINE_PROGRESS.json',dict(status='renders_complete' if len(done)==40 else 'available_results_processed',pid=None,done=done,waiting=waiting))
        except Exception as exc:
            save(N/'OFFLINE_STOP.json',dict(created=now(),error=type(exc).__name__+':'+str(exc),page=page,arm=arm))
            save(N/'OFFLINE_PROGRESS.json',dict(status='stopped',pid=None,done=done,waiting=waiting));raise


if __name__=='__main__':run()
