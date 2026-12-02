"""Offline paired summary after user-confirmed DeepSeek continuation."""
import hashlib,json
from pathlib import Path
from . import audit_results as audit
from .common import ROOT,N,read,save,sha,now
D=ROOT/'outputs/viewport-v7-deepseek-continuation-1-20261105'
G=ROOT/'outputs/viewport-v7-glm-continuation-1-20261105'

def main():
    audit.R=D;hashes=audit.audit_hashes();rows=[];models={}
    for model,dest in [('glm-5.3-flash',G/'glm-5.3-flash'),('deepseek-v4.1-flash',D/'deepseek-v4.1-flash')]:
        rs,s=audit.audit_model(model,dest);rows+=rs;models[model]=s
    assert len(rows)==12 and len({(r['model'],r['page']) for r in rows})==12
    assert all(m['complete_cohort'] for m in models.values())
    allowed=set(read(Path(__file__).with_name('DEEPSEEK_MODEL_PREFERENCE.json'))['accepted_reported_names'])
    assert set(models['deepseek-v4.1-flash']['ledger']['response_models'])<=allowed
    rec=read(D/'RECOVERY.json');prefix=(D/'deepseek-v4.1-flash/requests.jsonl').read_bytes()[:rec['ledger_prefix_bytes']]
    assert hashlib.sha256(prefix).hexdigest()==rec['ledger_prefix_sha256']
    assert prefix==(N/'deepseek-v4.1-flash/requests.jsonl').read_bytes()
    old=read(G/'REPORT.json')
    report={'created_utc':now(),'scope':old['scope'],'protocol':old['protocol'],'landmarks':old['landmarks'],'evaluation_addendum':old['evaluation_addendum'],
        'models':models,'rows':rows,'original_scores_unchanged':True,'new_14metric_scores':False,'aggregate_composite_score':None,
        'model_identity':{'preference':read(Path(__file__).with_name('DEEPSEEK_MODEL_PREFERENCE.json')),'original_stop_preserved':str(N/'GLOBAL_STOP.json'),
            'resolution':'User explicitly confirmed DeepSeek actual version v4.1-flash. Requested model fixed to deepseek-v4.1-flash; exact response aliases retained in ledger. Not independent provider version verification.'},
        'limitations':old['limitations'],'next_repairs_to_validate_offline':old['next_repairs_to_validate_offline'],'interpretation':old['interpretation']}
    save(D/'REPORT.json',report)
    artifact={'created_utc':now(),'hashes':hashes,'deepseek_prior10_ledger_prefix_equal':True,'fixed_rows':12,'all_render_typechecks':True,
        'review_arithmetic_recomputed':True,'postprocess_content_audit':'text/tree/typography/actions/asset dimensions unchanged; only recorded allowable spacing/width changes',
        'thresholds_unchanged':True,'physical_total':sum(v['ledger']['physical_started'] for v in models.values()),
        'no_open_requests':True,'audit_code_sha256':{str(f):sha(f) for f in [Path(__file__),Path(audit.__file__),Path(__file__).with_name('evaluation.py')]},
        'report_sha256':sha(D/'REPORT.json'),'reviews_sha256':{str(f):sha(f) for f in (N/'REVIEWS').rglob('*.json')}}
    save(D/'FINAL_AUDIT.json',artifact)
    print(json.dumps({k:{x:v[x] for x in ['counts','status_counts','initial_raw_valid_stages','observed_initial_stage_count','landmark_position_pass_count','ledger']} for k,v in models.items()},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
