"""Two additional independent repeats on the predeclared three-page subset."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
import argparse,fcntl,subprocess,sys
from viewport_v4.common import ROOT,read,save,sha
from viewport_v8.probe import system_proxy
from viewport_v3_live.client import StopRun
from .ablation_factorial_v2 import prepare as prepare_factor,run as run_factor
from .ablation_controls_v2 import PILOT,NODE
from .image_only_baseline_v1 import MODELS,decode,render
from .raw_perception_baseline_v1 import request
from .length_client_v1 import Client
from .length_policy_v1 import LADDERS

OUT=ROOT/'outputs/html20-ablation-repeats-v1-20261110'


def prepare():
    assert not OUT.exists();OUT.mkdir()
    inputroot=ROOT/'outputs/html20-ablation-g1c1-inputs-v1-20261110'
    for rep in [2,3]:
        root=OUT/f'repeat-{rep}';root.mkdir();full=root/'factorial'
        prepare_factor(inputroot,full)
        p=read(full/'PROTOCOL.json');p.update(pages=PILOT,replicate=rep,pilot=list(PILOT),cohort_use='Predeclared three-page repeated-sampling subset; report separately from the original20 mean. No best-of selection.')
        p['page_logical_cap']={page:p['page_logical_cap'][page] for page in PILOT}
        p['input_bindings'][str(Path(__file__).resolve())]=sha(Path(__file__).resolve());save(full/'PROTOCOL.json',p)
        raw=root/'raw';raw.mkdir();inputs=ROOT/'outputs/html20-raw-perception-v1-20261110/RAW_INPUTS.json';sources=ROOT/'outputs/html20-ablation-controls-v2-20261110/SOURCES.json'
        files=[Path(__file__).resolve(),inputs,sources]+[Path(__file__).with_name(n) for n in ['length_client_v1.py','length_policy_v1.py','length_transport_v1.py','raw_perception_baseline_v1.py','image_only_baseline_v1.py']]
        save(raw/'PROTOCOL.json',dict(status='authorized_prepared',pages=PILOT,models=MODELS,replicate=rep,length_ladders=LADDERS,inputs=str(inputs),sources=str(sources),
            authorization_reference='User requested all necessary ablations and controls on original20; these two repeats use only the same frozen three-page subset for variance.',
            input_bindings={str(f):sha(f) for f in files},selection='One independent fresh raw-perception generation per page/model/replicate; keep all, no best-of.'))
    save(OUT/'PROTOCOL.json',dict(pages=PILOT,models=MODELS,repeats=[1,2,3],repeat1_full=str(ROOT/'outputs/html20-ablation-g1c1-v2-20261110'),repeat1_raw='Original closed rawOCR/UIED outputs',pool_with_twenty=False,new_repeats=2))
    print('REPEATS_PREPARED',flush=True)


def raw_run(root):
    p=read(root/'PROTOCOL.json');inputs=read(p['inputs']);sources=read(p['sources']);proxy=system_proxy();stopped={m:Event() for m in MODELS}
    def one(t):
        m,page=t;folder=root/m/f'page-{page}';folder.mkdir(parents=True,exist_ok=True);out=folder/'RESULT.json'
        if out.exists():return
        if stopped[m].is_set():return
        with (folder/'process.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);client=Client(folder,m,root/'PROTOCOL.json',proxy)
            try:
                body,images=request(m,inputs[page]);text,_=client.call(f'p{page}-raw-repeat{p["replicate"]}',body,images);(folder/'response.txt').write_text(text)
                r=render(folder,decode(text),sources[page],NODE)
            except Exception as error:
                r=dict(status='failed',reason=type(error).__name__+':'+str(error))
                if isinstance(error,StopRun):stopped[m].set()
            finally:client.close()
            save(out,r);print('repeat',p['replicate'],m,page,'raw',r['status'],flush=True)
    with ThreadPoolExecutor(max_workers=3) as pool:list(pool.map(one,[(m,page) for page in PILOT for m in MODELS]))


def run(rep,kind):
    root=OUT/f'repeat-{rep}'/kind
    with (root/'run.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if kind=='factorial':run_factor(root,NODE,PILOT,MODELS)
        else:raw_run(root)


if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('operation',choices=['prepare','run']);a.add_argument('--repeat',type=int,choices=[2,3]);a.add_argument('--kind',choices=['factorial','raw']);v=a.parse_args()
    if v.operation=='prepare':prepare()
    else:run(v.repeat,v.kind)
