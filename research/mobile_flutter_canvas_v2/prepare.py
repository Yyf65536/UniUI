"""Offline variable-canvas adapter preparation, no paid clients or experiment selection."""
from .common import *
from . import runtime as rt
import subprocess,shutil

def main():
 assert not (N/'ADAPTER_PREFLIGHT.json').exists()
 N.mkdir(parents=True,exist_ok=True)
 assert not H.exists()
 subprocess.run(['cp','-cR',str(PRIOR/'harness'),str(H)],check=True)
 for f in (H/'android').rglob('*'):
  if f.is_file() and f.suffix in ('.kt','.kts','.xml') and 'build' not in f.parts and '.gradle' not in f.parts:
   s=f.read_text();v=s.replace('org.uniui.research.flutter_feedback20','org.uniui.research.flutter_canvas60')
   if s!=v:f.write_text(v)
 for f in (H/'lib').rglob('*.dart'):f.unlink()
 shutil.copyfile(Path(__file__).with_name('harness.dart'),H/'lib/main.dart')
 shutil.copyfile(ROOT/'research/mobile_flutter20_v1/dsl_runtime.dart',H/'lib/dsl_runtime.dart')
 save(N/'SCOPE.json',dict(offline_only=True,paid_calls=0,method_runtime_changed=False,
  change='Native capture shell reads exact source canvas height642/650/797; same width375, app-only capture, no system chrome or added inset. No resizing or cropping to make pages fit.',
  current20_method_and_results_read_only=True,candidate60_selection_unchanged=True,
  pending='Compile and capture parity; do not install while current20 owns Android lock'))
 print(rt.build('variable-canvas-observer'),flush=True)
if __name__=='__main__':main()
