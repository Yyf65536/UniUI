"""Operational same-image OCR cache and exact observed e5rt(13)/nilError local retries."""
from pathlib import Path
import json,hashlib,platform,subprocess,shutil,time,uuid
from .common import N,ROOT,read,save,sha
R=N/'ocr-runtime'
class LocalOCRStopped(BaseException):pass

def valid(path,binding):
 v=read(path)
 if v.get('image_sha256')!=binding['image_sha256'] or v.get('schema')!='apple-vision-blind-ui-eval-v1':raise LocalOCRStopped('INVALID_OCR_CACHE_BINDING:'+str(path))
 return v

def recognize(image,directory,binary):
 image,directory,binary=Path(image),Path(directory),Path(binary)
 binding=dict(image_sha256=sha(image),binary_sha256=sha(binary),os=platform.platform())
 expected=read(N/'PROTOCOL.json')['input_bindings'][str(binary.resolve())]
 assert binding['binary_sha256']==expected,'OCR_BINARY_DRIFT'
 directory.mkdir(parents=True,exist_ok=True);dest=directory/(binding['image_sha256']+'.json')
 if dest.exists():return valid(dest,binding),binding
 shared=R/'ocr-cache';shared.mkdir(exist_ok=True);cache=shared/(binding['image_sha256']+'.json');meta=shared/(binding['image_sha256']+'.binding.json')
 if cache.exists():
  assert read(meta)['binding']==binding and read(meta)['sha256']==sha(cache),'SHARED_OCR_BINDING_DRIFT'
  value=valid(cache,binding);shutil.copyfile(cache,dest);return value,binding
 attempts=R/'ocr-attempts'/binding['image_sha256'];attempts.mkdir(parents=True,exist_ok=False)
 for i in range(1,4):
  folder=attempts/str(i);folder.mkdir();output=folder/'output.json'
  try:proc=subprocess.run([str(binary),str(image),str(output)],capture_output=True,text=True,timeout=45)
  except subprocess.TimeoutExpired as e:
   save(folder/'ERROR.json',dict(type=type(e).__name__,binding=binding,image=str(image),timeout=45));raise LocalOCRStopped('OCR_TIMEOUT_NO_AUTOMATIC_RETRY')
  (folder/'stdout.txt').write_text(proc.stdout);(folder/'stderr.txt').write_text(proc.stderr)
  save(folder/'EXECUTION.json',dict(returncode=proc.returncode,binding=binding,image=str(image),binary=str(binary),output=str(output),attempt=i))
  if proc.returncode==0:
   value=valid(output,binding);shutil.copyfile(output,cache);save(meta,dict(binding=binding,sha256=sha(cache),source=str(output),attempt=i));shutil.copyfile(cache,dest)
   return value,binding
  retry=('e5rtError(' in proc.stderr and ', 13)' in proc.stderr) or proc.stderr.strip()=='Evaluation OCR failed: nilError'
  if not retry or i==3:raise LocalOCRStopped('OCR_FAILED_PRESERVED:'+str(folder))
  time.sleep((1,3)[i-1])
 raise AssertionError('UNREACHABLE')

def install():
 import run_blind_eval_twenty
 import mobile_feedback_v17.measurement as measurement
 run_blind_eval_twenty.recognize=recognize;measurement.recognize=recognize
