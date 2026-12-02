"""Isolated DeclarUI Flutter pilot; all prior experiments remain read-only."""
from pathlib import Path
import hashlib,json,os,uuid
ROOT=Path(__file__).resolve().parents[2]
N=ROOT/'outputs/mobile-declarui-flutter20-v1-20261120'
PRIOR=ROOT/'outputs/mobile-declarui20-v1-20261119'
FLUTTER_PRIOR=ROOT/'outputs/mobile-flutter20-v1-20261118'
UP=ROOT/'external/DeclarUI'
H=N/'harness'
PAGES=list(map(str,range(1,21)))
MODEL='deepseek-v4.1-flash'
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,v):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
 temp=p.with_name(p.name+'.'+uuid.uuid4().hex+'.tmp')
 temp.write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n');temp.replace(p)

