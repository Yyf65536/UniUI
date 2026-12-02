"""Flutter-native branch of the frozen v17 feedback schedule, fixed60 extension."""
from .common import *
from .client import Client,WindowClosed
from .emitter import Emitter
from viewport_v8.feedback_v6 import replay as deterministic
from mobile_feedback_v2_format.feedback import revise
from mobile_feedback_v17.transactions import replay as transactions
from mobile85_feedback_v17.replay import replay as refine
from viewport_v8.feedback_v5 import protected
import fcntl,traceback

def page(p):
 dest=N/'pages'/p/'feedback';dest.mkdir(parents=True,exist_ok=True);entry=read(N/'SOURCES.json')[p];emitter=Emitter();initial=N/'pages'/p/'initial'
 assert not (dest/'RESULT.json').exists(),'NO_REPEAT_PAGE'
 save(N/'PROGRESS.json',dict(page=p,stage='flutter_deterministic_feedback',updated=now()))
 prefix,_=deterministic(initial,dest/'deterministic',entry,emit=emitter)
 client=Client(dest/'api',MODEL,N/'PROTOCOL.json')
 try:
  save(N/'PROGRESS.json',dict(page=p,stage='flutter_model_patch',updated=now()))
  patch=revise(client,MODEL,p,entry,prefix,dest/'position-patch',emitter)
 finally:client.close()
 guarded=transactions(initial,prefix,dest/'position-patch',dest/'legacy-transactions',entry,emitter)
 save(N/'PROGRESS.json',dict(page=p,stage='flutter_v17_refinement',updated=now()))
 final=refine(guarded,dest/'revised-feedback',entry,emitter)
 # Frozen v17 explicitly permits source-proven container axis corrections.
 # Undo only those recorded accepted kind edits for the semantic invariant audit.
 from copy import deepcopy
 from mobile_feedback_v2_format.feedback import nodes
 checked=deepcopy(read(final/'local.json'));ix=nodes(checked)
 for step in read(dest/'revised-feedback/RESULT.json')['steps']:
  if step['stage']=='axis' and step['accepted']:
   for op in read(dest/("revised-feedback/"+step['label']+'-PROPOSAL.json'))['changes']:
    assert op['field']=='kind' and op['source_support'] and ix[op['node']]['kind']==op['after']
    ix[op['node']]['kind']=op['before']
 assert protected(read(initial/'local.json'))==protected(checked)
 cap=read(final/'render/GeneratedScreen.json');gate=read(final/'STRONG_GATE.json')
 save(dest/'RESULT.json',dict(page=p,model=MODEL,arm='flutter_feedback',status='success',render_folder=str(final),metrics=None,
   initial_folder=str(initial),native_feedback=True,source_generation_reused=True,
   first_generation_success=None,first_generation_note='No new source generation; original saved initial DSL reused',
   geometry_pass=cap['geometry_pass'],strict_geometry_pass=gate['geometry_check_passed'],strict_geometry_issues=gate['issues'],
   patch=patch,transactions=str(dest/'legacy-transactions/RESULT.json'),refinement=str(dest/'revised-feedback/RESULT.json'),
   all_content_tree_actions_leaf_styles_preserved=True,backend='FlutterAndroid',updated=now()))
 print('closed feedback',p,'strict',gate['geometry_check_passed'],'patch',patch['reason'],flush=True)

def main():
 with (N/'feedback.lock').open('a') as lock,(ROOT/'.local/mobile-android-capture.lock').open('a') as device:
  fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);fcntl.flock(device,fcntl.LOCK_EX|fcntl.LOCK_NB)
  protocol=read(N/'PROTOCOL.json')
  assert all(sha(f)==h for f,h in protocol['input_bindings'].items()),'INPUT_DRIFT'
  assert not list(N.glob('pages/*/feedback/RESULT.json')),'DO_NOT_REPEAT_FEEDBACK_RUN'
  save(N/'FEEDBACK_PROGRESS.json',dict(status='running',pid=os.getpid(),pages=PAGES,deadline=protocol['time_window']['end'],updated=now()))
  try:
   for p in PAGES:
    if not (N/'pages'/p/'initial').exists():
     save(N/'pages'/p/'feedback/RESULT.json',dict(page=p,model=MODEL,arm='flutter_feedback',status='failed',failure_stage='historical_upstream_initial_unavailable',render_folder=None,metrics=None,source_generation_reused=True,upstream_error=next(r['error'] for r in read(DATA/'metrics/RESULTS.json')['rows'] if r['page']==p and r['arm']=='no_visual_feedback')));continue
    page(p)
  except BaseException as exc:
   stop=dict(error=type(exc).__name__,detail=str(exc),traceback=traceback.format_exc(),updated=now())
   save(N/'RUN_STOP.json',stop);save(N/'DISPATCH_STOP.json',dict(stage='feedback',**stop))
   save(N/'ACTIVE_HANDOFF.json',dict(status='paused',reason=stop,closed_pages=len(list(N.glob('pages/*/feedback/RESULT.json'))),updated=now()))
   raise
  save(N/'FEEDBACK_COMPLETE.json',dict(status='complete',closed_pages=60,updated=now()))
if __name__=='__main__':main()
