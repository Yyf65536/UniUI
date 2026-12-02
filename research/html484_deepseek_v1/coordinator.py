"""A single finite, resumable all-dataset job; no recurring automation."""
from datetime import datetime,timezone
import fcntl,os,subprocess,sys,traceback
from .common import *


def command(module,*args,metrics=False):
    binary=METRIC_PYTHON if metrics else PYTHON
    subprocess.run([str(binary),'-u','-m',module,*map(str,args)],cwd=ROOT,check=True)


def main():
    with (OUT/'coordinator.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        cohort=read(OUT/'COHORT.json');plan=read(OUT/'PLAN.json')
        assert all(sha(f)==h for f,h in plan['code_bindings'].items())
        state=dict(pid=os.getpid(),status='running',started_utc=datetime.now(timezone.utc).isoformat(),scope='DeepSeek, HTML only, fixed484, retained50 plus fresh434',planned_batches=len(cohort['batches']))
        def update(**kwargs):
            state.update(kwargs,updated_utc=datetime.now(timezone.utc).isoformat());save(OUT/'COORDINATOR.json',state)
        update(stage='initial_report')
        try:
            command('html484_deepseek_v1.report',metrics=True)
            for index,pages in enumerate(cohort['batches']):
                if (OUT/'PROVIDER_STOP.json').exists():raise RuntimeError('RUN_PROVIDER_STOP')
                done=OUT/'batches'/f'{index:03d}'/'BATCH_CLOSED.json'
                if done.exists():continue
                update(batch=index,pages=pages,stage='source_preparation')
                command('html484_deepseek_v1.prepare','batch','--index',index)
                update(stage='offline_html_contract_and_generation')
                command('html484_deepseek_v1.runner','--index',index)
                update(stage='fourteen_metrics')
                command('html484_deepseek_v1.report','--measure',metrics=True)
                save_once(done,dict(status='closed',pages=pages,html_only=True))
            update(stage='final_report');command('html484_deepseek_v1.report','--measure',metrics=True)
            update(status='completed',stage='all484_closed',finished_utc=datetime.now(timezone.utc).isoformat())
        except BaseException as error:
            update(status='stopped_requires_diagnosis',exception=type(error).__name__+':'+str(error),finished_utc=datetime.now(timezone.utc).isoformat());raise


if __name__=='__main__':main()
