"""Offline replay on the fixed20 saved initial outputs; never expands a cohort."""
import sys,os,subprocess,json,fcntl,traceback,time
from pathlib import Path
from viewport_v4.common import ROOT,read,save,sha,now
from .render import Emitter
from .pipeline import compile_checked
from viewport_v8.feedback_v5 import protected
from .measurement import attach
from .frames import repair as frame_repair
from .recovery import repair as recovery_repair
from .transactions import replay as patch_transactions
from .repair import axis_repair,surface_repair,spacing_repair,accept

OLD=ROOT/'outputs/mobile-feedback20-e2e-v16-20261116'
N=ROOT/'outputs/mobile-feedback20-development-v17-20261116'
PY=ROOT/'.local/perceptual-metrics-venv/bin/python'


def prepare():
    assert not (N/'PROTOCOL.json').exists()
    files=list(Path(__file__).parent.glob('*.py'))+[ROOT/'research/mobile_feedback_v4/repair.py',N/'STABILITY_GATE.json',N/'CROSS_TRACK_REGRESSION_TEST.json',N/'UNDERLINE_REGRESSION_TEST.json',N/'BUTTON_AXIS_REGRESSION_TEST.json',ROOT/'research/mobile_feedback_v17_tests.py']
    old=read(OLD/'PROTOCOL.json');bindings=dict(old['input_bindings'])
    prior=read(OLD/'CLOSURE.json')['artifact_bindings']
    assert all(sha(f)==h for f,h in prior.items())
    bindings.update(prior)
    for name in ('SOURCES','SOURCE_GOLD','COHORT'):
        (N/(name+'.json')).write_bytes((OLD/(name+'.json')).read_bytes());files.append(N/(name+'.json'))
    files += [OLD/'metrics/RESULTS.json',OLD/'SUMMARY.json',N/'SCOPE.json']
    for p in range(1,21):
        d=OLD/'pages'/str(p); final=Path(next(r['render_folder'] for r in read(OLD/'metrics/RESULTS.json')['rows'] if r['page']==str(p) and r['arm']=='full'))
        files += list((d/'position-patch').glob('*.json'))
        det=Path(read(d/'deterministic/RESULT.json')['final_folder'])
        files += [det/x for x in ['local.json','shallow.json','STRONG_GATE.json','render/GeneratedScreen.json','render/GeneratedScreen.png']]
        files += [d/'deterministic/RESULT.json']+[final/x for x in ['local.json','shallow.json','STRONG_GATE.json','render/GeneratedScreen.json','render/GeneratedScreen.png']]
    bindings.update({str(f):sha(f) for f in files})
    save(N/'PROTOCOL.json',dict(pages=list(map(str,range(1,21))),input_bindings=bindings,
        new_api_calls=0,source_run=str(OLD),start_from='Fresh-v16 outputs reused offline. Guard the legacy deterministic prefix, then replay the single saved model patch as disjoint node transactions with both original runtime checks and symmetric OCR/pixel checks; no score selection',generation='All fresh-v16 initial outputs reused; no additional API call or new generation',
        correspondence='Joint ordered injective leaf-to-OCR assignment; unresolved ambiguity stays unbound; no generated-coordinate nearest matching',pixel_jitter_guard='Identical DOM coordinates AND identical local RGB bytes cannot represent actual movement or gain; full-image evaluation remains unchanged',cross_axis_semantics='Intrinsic transparent containers in fixed centered cross tracks use bounded margins to translate without enlarging their boxes; all original strict gates remain',
        schedule=['source_axis','source_surface','source_visible_text_recovery','source_control_frames','source_spacing_1','source_spacing_2','source_spacing_3'],
        auto_width_axis='A sole auto-width button in a row with stretch can be source-proven to need horizontal stretch: unique source caption/frame, source frame aspect>=3 and bounds within24 of the padded ownership track. Change row to column without changing declared width, flex, content or leaf styles. Filled opaque control evidence supplements straight-edge rectangles; strict gates and numeric repair limits unchanged.',
        underlined_inputs='Control-frame stage also recognizes one-to-one ordered thin horizontal source strokes in input-containing groups, requiring two exact OCR label anchors including an input placeholder/value. Only existing container padding/width/gap may change, delta<=24 and padding<=48; every mapped stroke must improve after strict render.',
        transaction_policy='Disjoint spacing targets validated one at a time; source geometric acceptance, no metric selection; every visible text leaf must be anchored.',structural_fallback='Only for independently source-proven axis correction with fewer unchanged-validator violations and original DOM position nonregression when no OCR position gain is measurable.',measurement='Source and render use identically configured OCR glyph boxes; DOM maps and protects DSL node identity. No image similarity metric in selection.',selection='Single predefined proposal per stage; source geometry acceptance only, never image metrics',
        no_automatic_expansion=True,report_to_user_before_any_expansion=True,
        constraints='Original strict DSL/compiler/gates; identical text/content/actions/child order/leaf styles; no font shrink, clipping or deletion',
        caveat='Development on exposed20, no independent-test claim. Does not imply future success or statistical significance.',created=now()))
    for i in range(3):
        w=N/'workers'/str(i);w.mkdir(parents=True,exist_ok=True)
        subprocess.run(['cp','-cR',str(OLD/'workers'/str(i)/'expo'),str(w/'expo')],check=True)


def page(p,emitter,sources):
    entry=sources[p];dest=N/'pages'/p;dest.mkdir(parents=True,exist_ok=True)
    if (dest/'RESULT.json').exists():return
    source=Path(next(r['render_folder'] for r in read(OLD/'metrics/RESULTS.json')['rows'] if r['page']==p and r['arm']=='full'));final=source
    rows=read(OLD/'metrics/RESULTS.json')['rows']
    nv=Path(next(r['render_folder'] for r in rows if r['page']==p and r['arm']=='no_visual_feedback'))
    det=Path(read(OLD/'pages'/p/'deterministic/RESULT.json')['final_folder'])
    source=patch_transactions(nv,det,OLD/'pages'/p/'position-patch',dest/'legacy-transactions',entry,emitter)
    emitter(dest/'backend',read(source/'shallow.json'),read(source/'local.json'),entry)
    final=dest/'backend'
    steps=[]
    for k in ['axis','surface','recovery','frames','spacing1','spacing2','spacing3']:
        shallow,local=read(final/'shallow.json'),read(final/'local.json');capture=read(final/'render/GeneratedScreen.json')
        entry,capture=attach(entry,local,capture,final/'render/GeneratedScreen.png',dest/'feedback-ocr')
        sh=shallow
        if k=='axis':sh,lo,proof=axis_repair(shallow,local,entry)
        elif k=='surface':lo,proof=surface_repair(local,entry)
        elif k=='frames':lo,proof=frame_repair(local,entry,capture)
        elif k=='recovery':lo,proof=recovery_repair(local,entry,capture)
        else:lo,proof=spacing_repair(local,entry,capture,int(k[-1]))
        # A bad target must not discard independent safe targets elsewhere.
        # Targets are disjoint, fixed by source evidence before any candidate score.
        transactions=[proof]
        if k.startswith('spacing') and proof['targets']:
            transactions=[dict(proof,targets=[target],changes=[op for op in proof['changes'] if op['node']==target['node']]) for target in proof['targets']]
        changed_stage=False
        for ti,proposal in enumerate(transactions):
            label=k+('-t'+str(ti+1) if k.startswith('spacing') else '')
            save(dest/(label+'-PROPOSAL.json'),proposal)
            result=dict(stage=k,label=label,input=str(final),changes=len(proposal['changes']),accepted=False)
            if proposal['changes']:
                target=dest/label
                try:
                    if k.startswith('spacing'):
                        from copy import deepcopy
                        from mobile_feedback_v2_format.feedback import nodes
                        lo=deepcopy(read(final/'local.json'));ix=nodes(lo)
                        for op in proposal['changes']:
                            assert ix[op['node']]['style'].get(op['field'])==op['before']
                            ix[op['node']]['style'][op['field']]=op['after']
                        capture=read(final/'render/GeneratedScreen.json')
                        entry,capture=attach(entry,read(final/'local.json'),capture,final/'render/GeneratedScreen.png',dest/'feedback-ocr')
                    compile_checked(sh,lo,entry)
                    emitter(target,sh,lo,entry)
                    _,after=attach(entry,lo,read(target/'render/GeneratedScreen.json'),target/'render/GeneratedScreen.png',dest/'feedback-ocr')
                    good,reason=accept(lo,entry,capture,after,read(final/'STRONG_GATE.json'),read(target/'STRONG_GATE.json'),proposal,k)
                    result.update(accepted=good,reason=reason,candidate=str(target))
                    if good:final=target;changed_stage=True
                except Exception as exc:
                    result.update(reason='CANDIDATE_REJECTED:'+type(exc).__name__+':'+str(exc))
                    save(dest/(label+'-ERROR.json'),dict(error=str(exc),traceback=traceback.format_exc()))
            else:result['reason']='NO_SUPPORTED_CHANGE'
            steps.append(result);save(dest/(label+'-DECISION.json'),result)
        if k.startswith('spacing') and not changed_stage:break
    save(dest/'RESULT.json',dict(page=p,render_folder=str(final),status='success',new_api_calls=0,steps=steps,
        original_initial=str(OLD/'pages'/p/'initial'),source_input=str(source),backend=str(dest/'backend'),first_generation_success=read(OLD/'pages'/p/'initial/GENERATION_RESULT.json')['all_stages_first']))
    print('closed',p,[(s['stage'],s['accepted']) for s in steps],flush=True)


def worker(i):
    protocol=read(N/'PROTOCOL.json');assert all(sha(f)==h for f,h in protocol['input_bindings'].items())
    sources=read(N/'SOURCES.json');gold=read(N/'SOURCE_GOLD.json');w=N/'workers'/str(i)
    with (w/'process.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        for p in protocol['pages'][i::3]:
            save(w/'PROGRESS.json',dict(page=p,updated=now()))
            page(p,Emitter(gold[p],w/'expo',port=8811+i),sources)


def finish():
    rows=[];old=read(OLD/'metrics/RESULTS.json')['rows'];index={(r['page'],r['arm']):r for r in old}
    for p in map(str,range(1,21)):
        r=read(N/'pages'/p/'RESULT.json')
        rows.append(dict(model='deepseek-v4.1-flash',page=p,arm='feedback_v17',status='success',render_folder=r['render_folder'],metrics=None,
                         first_generation_success=index[p,'full']['first_generation_success']))
    save(N/'METRIC_MANIFEST.json',dict(sources=str(N/'SOURCES.json'),rows=rows))
    from paper_pipeline_v1_1.metrics import run as metric_run
    result=metric_run(N/'METRIC_MANIFEST.json',N/'metrics')
    import statistics,math
    metrics=list(result['rows'][0]['metrics']);summaries={}
    for arm in ['no_visual_feedback','full','feedback_v17']:
        rs=result['rows'] if arm=='feedback_v17' else [index[p,arm] for p in map(str,range(1,21))]
        summaries[arm]={k:dict(n=len(v:=[r['metrics'][k] for r in rs if type(r['metrics'][k]) in (int,float) and math.isfinite(r['metrics'][k])]),mean=statistics.fmean(v) if v else None) for k in metrics}
    save(N/'SUMMARY.json',dict(arms=summaries,rows=20,new_api_calls=0,all_original_scores_preserved=True,no_automatic_expansion=True,created=now()))
    save(N/'PROGRESS.json',dict(status='complete',closed_pages=20,total=20,updated=now()))


def run():
    N.mkdir(parents=True,exist_ok=True)
    assert read(N/'SCOPE.json')['scope']==20
    prepare();procs=[]
    for i in range(3):
        with (N/'workers'/str(i)/'worker.log').open('ab',buffering=0) as log:
            procs.append(subprocess.Popen([str(PY),'-u','-m','mobile_feedback_v17.run','worker',str(i)],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT))
    save(N/'ACTIVE_HANDOFF.json',dict(status='offline_running',pid=os.getpid(),worker_pids=[p.pid for p in procs],new_api_calls=0,no_automatic_expansion=True,updated=now()))
    while any(p.poll() is None for p in procs):
        save(N/'PROGRESS.json',dict(status='offline_running',closed_pages=len(list((N/'pages').glob('*/RESULT.json'))),total=20,updated=now()));time.sleep(5)
    assert all(p.returncode==0 for p in procs),[p.returncode for p in procs]
    finish()

if __name__=='__main__':
    if len(sys.argv)>1:worker(int(sys.argv[2]))
    else:run()
