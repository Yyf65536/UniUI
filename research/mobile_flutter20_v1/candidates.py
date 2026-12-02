"""Separate safe render availability from unchanged style conformance checks.

Never remove or repair forbidden styling. Score every safely compilable output,
and retain the original static-failure receipts as constraint failures.
"""
from pathlib import Path
import shutil
from .runtime import N,read,save,sha,registry,build,install,capture
from .run import analyze

# These are visual/style violations, not access to external execution resources.
SCORABLE_NONCONFORMANCE={
 'DISPLAY_TEXT_LINE_CEILING',
 'FORBIDDEN_CODE:ClipRect','FORBIDDEN_CODE:ClipRRect','FORBIDDEN_CODE:ClipOval',
 'FORBIDDEN_CODE:ClipPath','FORBIDDEN_CODE:FittedBox','FORBIDDEN_CODE:OverflowBox',
 'FORBIDDEN_CODE:SizedOverflowBox','FORBIDDEN_CODE:ShaderMask',
 'FORBIDDEN_CODE:Visibility','FORBIDDEN_CODE:Offstage',
 'FORBIDDEN_CODE:textScaleFactor','FORBIDDEN_CODE:textScaler',
 r'FORBIDDEN_CODE:\bTextOverflow \.(?: ellipsis| fade| clip)\b',
 r'FORBIDDEN_CODE:\bClip \. (?!none\b)\w+',
 r'FORBIDDEN_CODE:\bTransform \. (?:scale|transform)\b',
}

def prepare_candidates():
 rows=[]
 for page in map(str,range(1,21)):
  for arm in ['full','no_visual_feedback','direct']:
   folder=N/'pages'/page/arm
   rec=dict(page=page,arm=arm,folder=str(folder),constraint_pass=True)
   if arm!='direct':rec['source']=str(folder/'GeneratedScreen.dart')
   else:
    gen=read(folder/'GENERATION_V2.json');phase='repair' if gen['compiler_repair'] else 'initial'
    attempt=read(folder/phase/'ATTEMPT.json');issues=attempt['validation']['issues']
    rec.update(constraint_pass=not issues,constraint_issues=issues,source=gen['chosen'],
     first_dart_analysis_success=gen['first_dart_analysis_success'],initial_generation_success=gen['initial_generation_success'],
     compiler_repair=gen['compiler_repair'])
    if not attempt['validation']['passed']:
     if set(issues)<=SCORABLE_NONCONFORMANCE and rec['source']:
      check=analyze(rec['source'],folder/'nonconformance-analysis')
      rec.update(analysis_pass=check['passed'])
     else:rec['analysis_pass']=False
    else:rec['analysis_pass']=gen['analysis_pass']
    if not rec['analysis_pass']:rec['source']=None
   if rec['source']:rec['source_sha256']=sha(rec['source'])
   rows.append(rec)
 save(N/'RENDER_CANDIDATES.json',{'rows':rows,'policy':'Safe compilable nonconforming source remains scored, never edited; conformance remains false. No additional generation.'})
 save(N/'CONFORMANCE_SEPARATION.json',{'reason':'Avoid excluding a visually scorable direct page solely for maxLines or similar style violations. This applies to all arms. The frozen validator and its original failure stay unchanged; no content edits, relaxations of pass criteria or new model requests.',
 'scorable_nonconformance':sorted(SCORABLE_NONCONFORMANCE),'created_before_final_scoring':True})
 return rows

def run(label='native-final-v1'):
 destinations=[N/(label+'-build.log'),N/(label+'-BUILD.json'),N/'builds'/label]
 destinations += [N/'pages'/str(p)/arm/label for p in range(1,21) for arm in ['full','no_visual_feedback','direct']]
 existing=[str(p) for p in destinations if p.exists()]
 if existing:raise RuntimeError('FRESH_CAPTURE_LABEL_REQUIRED:'+str(existing))
 rows=prepare_candidates()
 entries=[(x['page'],x['arm'],Path(x['source'])) for x in rows if x['source']]
 registry(entries);apk=build(label);receipt=read(N/(label+'-BUILD.json'));health=install(apk)
 assert len(health['cases'])==len(entries)
 for row in rows:
  folder=Path(row['folder']);parent_result=folder/'RESULT.json'
  dest=folder/label
  if dest.exists():raise RuntimeError('REFUSE_OVERWRITE_CAPTURE:'+str(dest))
  if parent_result.exists():
   archive=folder/'GENERATION_STAGE_RESULT.json'
   if archive.exists():raise RuntimeError('ALREADY_CAPTURED_OR_ARCHIVED')
   shutil.copyfile(parent_result,archive)
  if row['source']:
   assert sha(row['source'])==row['source_sha256']
   try:
    result=capture(row['page'],row['arm'],dest,receipt)
   except Exception as exc:
    evidence={'type':type(exc).__name__,'message':str(exc)}
    if hasattr(exc,'read'):
     evidence['native_response']=exc.read().decode('utf-8',errors='replace')
    save(dest/'CAPTURE_ERROR.json',evidence)
    result=dict(page=row['page'],arm=row['arm'],status='failed',failure_stage='native_capture',
     build_success=True,render_success=False,render_folder=None,geometry_pass=None,backend='FlutterAndroid',error=evidence)
   result.update({k:v for k,v in row.items() if k not in ('folder','source')})
   save(dest/'RESULT.json',result)
  else:
   result=dict(row,status='failed',failure_stage='compile_or_unsafe_source',build_success=False,render_success=False,render_folder=None,geometry_pass=None)
  save(parent_result,result)
  print('final',row['page'],row['arm'],result['status'],'constraints',row['constraint_pass'],flush=True)

if __name__=='__main__':run()
