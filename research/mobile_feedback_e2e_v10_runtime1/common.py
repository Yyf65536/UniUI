from pathlib import Path
from mobile_en20_v2.common import ROOT,GUI,MODEL,read,save,sha,now
N=ROOT/'outputs/mobile-feedback20-e2e-v10-runtime1-20261116'
OLD=ROOT/'outputs/mobile-en20-feedback-v2-format-20261115'

# Unique temporary names make independent worker failure receipts atomic.
import os,uuid,json
def save(p,v):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_name(p.name+'.'+str(os.getpid())+'.'+uuid.uuid4().hex+'.tmp');tmp.write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n');tmp.replace(p)
