"""Isolated DeclarUI single-page recovery; historical runs are read-only."""
from pathlib import Path
import hashlib,json,os,uuid
ROOT=Path(__file__).resolve().parents[2]
N=ROOT/'outputs/mobile-declarui20-v1-20261119'
UP=ROOT/'external/DeclarUI'
PAGES=list(map(str,range(1,21)))
MODEL='deepseek-v4.1-flash'
HISTORY=ROOT/'outputs/mobile228-feedback-v17-continuation-1-20261117/metrics/RESULTS.json'
SOURCES=ROOT/'outputs/mobile-flutter20-v1-20261118/SOURCES.json'
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,v):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
 tmp=p.with_name(p.name+'.'+uuid.uuid4().hex+'.tmp')
 tmp.write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n');tmp.replace(p)
