#!/usr/bin/env python3
"""Review every indexed release file; emit content inventory without secret values."""
from pathlib import Path
import argparse,subprocess,re,json,hashlib
ROOT=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser();p.add_argument('--write',action='store_true');a=p.parse_args()
paths=subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode().split('\0')
records=[];errors=[]
for name in sorted(filter(None,paths)):
 if name=='replication/release_manifest.json':continue
 path=ROOT/name
 if not path.is_file():errors.append((name,'missing indexed file'));continue
 if any(part in {'.git','node_modules','oh_modules','.hvigor','__pycache__','.dart_tool','outputs','data','logs'} for part in Path(name).parts) or path.suffix.lower() in {'.pyc','.env','.pem','.p12','.cer','.hap','.apk','.log','.ipynb'} or re.search(r'participant|questionnaire|raw.responses',name,re.I):
  errors.append((name,'excluded publication class'))
 b=path.read_bytes()
 try:
  text=b.decode()
  if re.search(r'\bsk-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{25,}|-----BEGIN (?:RSA |OPENSSH )?PRIVATE KEY',text):errors.append((name,'credential pattern'))
  if re.search(r'(?:api[_-]?key|password|authorization|access[_-]?token)\s*[:=]\s*[\x27\x22][A-Za-z0-9_\-]{16,}',text,re.I):errors.append((name,'literal credential candidate'))
  if re.search(r'/Users/[A-Za-z0-9_-]+/',text):errors.append((name,'workstation path'))
 except UnicodeDecodeError:
  if name not in {'examples/synthetic/source.png','examples/synthetic/expected-render.png'}:errors.append((name,'unreviewed binary'))
 if name.startswith(('research/','src/','archive/','backends/')):role='first-party experimental source or documented portable extraction'
 elif name.startswith('replication/'):role='normalized numeric/hash records, contract examples, or generated tables'
 elif name.startswith(('examples/','renderers/')):role='project-authored fixture/runner or dependency manifest; no dependency binaries'
 else:role='release support code, documentation, license or configuration'
 records.append({'path':name,'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest(),'publication_basis':role})
if errors:
 print(json.dumps({'rejected_locations':errors},indent=2));raise SystemExit(1)
value={'review':'path/type, provenance, credential-literal and workstation-path checks plus documented artifact-class review','manifest_excludes_self':True,'file_count':len(records),'files':records}
out=ROOT/'replication/release_manifest.json'
if a.write:out.write_text(json.dumps(value,indent=2)+'\n')
else:assert json.loads(out.read_text())==value,'Release manifest differs; re-review changed files'
print(f'Reviewed {len(records)} indexed files; no excluded publication classes or credential candidates')
