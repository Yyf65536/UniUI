"""Process only newly available generation/review receipts; never calls a model."""
import time
from . import model_study59_offline as offline
from .model_study59 import N
from viewport_v4.common import read

def run():
    previous=None
    while True:
        state=read(N/'PROGRESS.json')
        signature=(state['completed_tasks'],len(list(N.glob('direct_rn/page-*/EXECUTION_REVIEW.json'))),state['status'])
        if signature!=previous:
            offline.run();previous=signature
        local=read(N/'OFFLINE_PROGRESS.json')
        if len(local.get('done',[]))==40:return
        if state['status']=='stopped':return
        time.sleep(10)

if __name__=='__main__':run()
