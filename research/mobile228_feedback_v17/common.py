from pathlib import Path
from mobile_en20_v2.common import ROOT,GUI,MODEL,read,save,sha,now
N=ROOT/'outputs/mobile228-feedback-v17-20261117'
OLD=ROOT/'outputs/mobile-en20-feedback-v2-format-20261115'

# Unique temporary names make independent worker failure receipts atomic.
import os,uuid,json
def save(p,v):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_name(p.name+'.'+str(os.getpid())+'.'+uuid.uuid4().hex+'.tmp');tmp.write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n');tmp.replace(p)

WORKERS=6
PAGES=list(map(str,range(1,229)))
NEW=list(map(str,range(86,229)))
PRIOR=ROOT/'outputs/mobile85-feedback-v17-20261117'
DIRECT=ROOT/'outputs/mobile-en85-feedback-v2-20261115'
DATA=ROOT/'outputs/mobile-combined228-feedback-v2-20261115'
ARMS=['image_only','raw_perception','raw_perception_budget','no_visual_feedback','previous_feedback','feedback_v10','full']
STRUCTURED=ARMS[3:]
