"""Pre-call prospective validation binding; never selects pages from scores."""
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path


PARAMETERS=('model','perception_frame','local_repair_mode','local_prompt_contract','local_structure','local_repairs','installed_codegen_contract','region_registry_contract')
METRICS=['ssim_rgb_fullframe_v1','clip_letterbox_canonical_v1','clip_stretch_canonical_v1']


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def implementation_hashes(root):
    root=Path(root);files=set()
    for directory in ('src/uniui','prompts','scripts'):
        for path in (root/directory).rglob('*'):
            if path.is_file() and path.suffix in ('.py','.md','.js','.cjs') and '__pycache__' not in path.parts:
                files.add(path)
    files.update(p for p in (root/'renderers').glob('*') if p.is_file() and p.suffix in ('.js','.cjs'))
    expo=root/'renderers/expo-runner'
    files.update(p for p in expo.glob('*.json') if p.is_file())
    for directory in ('app','components'):
        files.update(p for p in (expo/directory).rglob('*.tsx') if 'generated' not in p.relative_to(expo).parts)
    config=root/'configs/gpt_example.yaml'
    if config.exists():files.add(config)
    # Runtime copied GeneratedComponent.tsx and screenshot/build outputs are NOT implementation.
    hashes={str(p.relative_to(root)):digest(p) for p in sorted(files)}
    if not hashes:raise ValueError('FREEZE_EMPTY_IMPLEMENTATION')
    return hashes


def signature(data):
    unsigned={k:v for k,v in data.items() if k!='manifest_sha256'}
    return hashlib.sha256(json.dumps(unsigned,sort_keys=True,ensure_ascii=False,
        separators=(',',':'),allow_nan=False).encode()).hexdigest()


def build_manifest(root,cohort,release,candidates,external_files,reason,installed_audit=None):
    cohort,release=Path(cohort),Path(release)
    data=json.loads(cohort.read_text())
    pages=[str(r['page']) for r in data['selected']['prospective_holdout']]
    if not pages or len(pages)!=len(set(pages)):raise ValueError('FREEZE_HOLDOUT_PAGES_REQUIRED')
    if not candidates or any(set(c)!=set(PARAMETERS) for c in candidates):
        raise ValueError('FREEZE_CANDIDATE_PARAMETERS_REQUIRED')
    if any(type(c['local_repairs']) is not int or c['local_repairs'] not in (2,4) for c in candidates):
        raise ValueError('FREEZE_REPAIR_BUDGET_REQUIRED')
    if any(c['local_structure'] not in ('nested','semantic_leaves_v1') for c in candidates):
        raise ValueError('FREEZE_LOCAL_STRUCTURE_REQUIRED')
    if any(c['region_registry_contract'] not in ('inline_v1','bound_arrow_v1') for c in candidates):
        raise ValueError('FREEZE_REGION_REGISTRY_CONTRACT_REQUIRED')
    if len({json.dumps(c,sort_keys=True) for c in candidates})!=len(candidates):
        raise ValueError('FREEZE_DUPLICATE_CANDIDATE')
    if not isinstance(reason,str) or not reason.strip():raise ValueError('FREEZE_SELECTION_REASON_REQUIRED')
    inputs={str(Path(p).resolve()):digest(p) for p in [cohort,release/'manifest.json',*external_files]}
    result={'schema':'night-validation-freeze-v1','created_utc':datetime.now(timezone.utc).isoformat(),
        'pages':pages,'candidates':candidates,'reason':reason,
        'input_release':str(release.resolve()),'cohort':str(cohort.resolve()),'external_hashes':inputs,
        'implementation_hashes':implementation_hashes(root),'installed_codegen_contract_audit':installed_audit,
        'metrics':METRICS,'conditions':['direct','legacy_original','curated_original','curated_scaffold'],
        'feedback_rounds':0,'local_repairs_per_page':'explicit per candidate','local_repairs_per_group':1,
        'holdout_qualification':data.get('holdout_qualification'),
        'policy':'Freeze before these prospective results. No score-based replacement, tuning, best-of selection or hidden retries. Failures retained. Historical exposure qualification remains.'}
    result['manifest_sha256']=signature(result)
    return result


def verify_manifest(root,path,page,parameters,release,installed_audit=None):
    if path is None:raise ValueError('VALIDATION_FREEZE_REQUIRED_BEFORE_CALLS')
    data=json.loads(Path(path).read_text())
    if data.get('schema')!='night-validation-freeze-v1' or data.get('manifest_sha256')!=signature(data):
        raise ValueError('VALIDATION_FREEZE_SIGNATURE_MISMATCH')
    if str(page) not in data['pages'] or parameters not in data['candidates']:
        raise ValueError('VALIDATION_PAGE_OR_CANDIDATE_NOT_FROZEN')
    if str(Path(release).resolve())!=data['input_release']:
        raise ValueError('VALIDATION_INPUT_RELEASE_CHANGED')
    if implementation_hashes(root)!=data['implementation_hashes']:
        raise ValueError('VALIDATION_IMPLEMENTATION_CHANGED')
    for external,expected in data['external_hashes'].items():
        if digest(external)!=expected:raise ValueError('VALIDATION_INPUT_CHANGED:'+external)
    if parameters['installed_codegen_contract'] and installed_audit!=data['installed_codegen_contract_audit']:
        raise ValueError('VALIDATION_INSTALLED_DEPENDENCIES_CHANGED')
    return {'path':str(Path(path).resolve()),'file_sha256':digest(path),'manifest_sha256':data['manifest_sha256']}
