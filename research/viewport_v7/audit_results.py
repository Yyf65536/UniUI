"""Offline audit and aggregation of the fixed paired test; never calls providers."""
import json,math,statistics,collections
from pathlib import Path
from .common import ROOT,N,PAGES,SOURCE,read,save,sha,now
from .evaluation import evaluate
R=ROOT/'outputs/viewport-v7-glm-continuation-1-20261105'

def audit_content(first,final,pagefolder):
    spacing={'gap','padding','paddingTop','paddingBottom','paddingLeft','paddingRight','marginTop','marginBottom','marginLeft','marginRight'}
    track_changes={c['node']:c for s in read(pagefolder/'POSTPROCESS.json')['steps'] if s['kind']=='track_expansion' for c in s['changes']}
    changes=[]
    def compare(a,b,path):
        assert type(a)==type(b) or isinstance(a,(int,float)) and isinstance(b,(int,float)),path
        if isinstance(a,dict):
            assert a.keys()==b.keys(),path
            for k in a:
                if k=='style':
                    assert a[k].keys()==b[k].keys(),path
                    for key,val in a[k].items():
                        out=b[k][key]
                        if val==out:continue
                        if key in spacing:
                            assert isinstance(val,(int,float)) and val>0 and 0<=out<=val,(path,key)
                        else:
                            c=track_changes.get(a['id']);assert key=='width' and c and c['before']==val and c['after']==out and out>val,(path,key)
                        changes.append({'node':a['id'],'style':key,'before':val,'after':out})
                else:compare(a[k],b[k],path+'/'+k)
        elif isinstance(a,list):
            assert len(a)==len(b),path
            for i,(x,y) in enumerate(zip(a,b)):compare(x,y,path+'/'+str(i))
        else:assert a==b,path
    compare(read(Path(first)/'local.json'),read(Path(final)/'local.json'),'')
    assert read(Path(first)/'shallow.json')==read(Path(final)/'shallow.json')
    return {'all_content_tree_typography_actions_asset_dimensions_preserved':True,'allowed_style_changes':len(changes)}

def audit_hashes():
    checked={};manifests={};pending=[R/'IMPLEMENTATION_FREEZE.json',R/'PRESERVED_BEFORE.json']
    while pending:
        f=pending.pop()
        if str(f) in manifests:continue
        values=read(f);assert isinstance(values,dict)
        manifests[str(f)]=sha(f)
        for path,digest in values.items():
            assert isinstance(digest,str) and len(digest)==64,(f,path)
            assert sha(path)==digest,path
            checked[path]=digest
            if 'PRESERVED' in Path(path).name and Path(path).suffix=='.json':pending.append(Path(path))
    return {'checked_files':len(checked),'manifests':manifests,'all_equal':True}

def audit_ledger(dest,model):
    es=[json.loads(l) for l in (dest/'requests.jsonl').read_text().splitlines()]
    starts={};ends={};by_stage=collections.Counter();models=collections.Counter()
    for e in es:
        rid=e['request_id']
        if e['event']=='started':
            assert rid not in starts;starts[rid]=e;by_stage[e['stage']]+=1
            q=read(e['request_file'])
            assert q['model']==model and q['sdk_retries']==0 and q['max_output_tokens']==16384
            assert q['response_format']=={'type':'json_object'}
            assert q['endpoint']=='https://gateway.example.invalid/v1/chat/completions'
            assert q['body_sha256']==e['body_sha256']
            for im in q['images']:assert sha(im['path'])==im['sha256']
        else:
            assert rid in starts and rid not in ends;ends[rid]=e
            if e['event']=='completed':
                raw=read(e['response_file']);assert raw['model']==e['response_model'];models[raw['model']]+=1
    assert set(starts)==set(ends),'OPEN_REQUESTS'
    assert len(starts)<=48 and max(by_stage.values())<=3
    assert all(e['event']=='completed' for e in ends.values()),'Unexpected transport failure needs explicit audit'
    if model=='glm-5.3-flash':assert set(models)=={model}
    return {'physical_started':len(starts),'completed':len(ends),'failed':0,'in_flight':0,'cap':48,'response_models':dict(models),'stage_attempts':dict(by_stage)}

def audit_model(model,dest):
    p=read(dest/'PROGRESS.json');assert p['pid'] is None
    ledger=audit_ledger(dest,model);rows=[]
    initial_observations=[read(f) for f in dest.glob('page-*/*/v1.VALIDATION.json')]
    for page in PAGES:
        folder=dest/f'page-{page}';result=p['pages'].get(page)
        stagefiles=sorted(folder.glob('*/ACCEPTED.json'))
        stage_meta=[read(f) for f in stagefiles]
        expected=math.ceil(len(read(SOURCE)[page]['preflight']['groups'])/12)+math.ceil(len(read(SOURCE)[page]['preflight']['groups'])/3)
        raw_schema=len(stage_meta)==expected and all(a['attempt']==1 and a['observations'][0]['raw_schema_valid'] for a in stage_meta)
        pipeline_schema=len(stage_meta)==expected and all(a['attempt']==1 and a['observations'][0]['pipeline_schema_valid'] for a in stage_meta)
        issues=[]
        for f in sorted(folder.glob('*/v*.VALIDATION.json')):
            v=read(f)
            if not v['pipeline_schema_valid']:issues.append({'path':str(f),'codes':dict(collections.Counter(i['code'] for i in v['issues']))})
        row={'model':model,'page':page,'status':result['status'] if result else ('interrupted' if folder.exists() else 'not_run'),
            'expected_stages':expected,'accepted_stages':len(stage_meta),'raw_first_schema':raw_schema if result else None,
            'pipeline_first_schema':pipeline_schema if result else None,'schema_corrected_batches':sum(a['attempt']==2 for a in stage_meta),
            'adapted_batches':sum(a['automatic_structural_repair'] for a in stage_meta),'validation_failures':issues,
            'first_geometry_success':False if result else None,'raw_first_layout_usable':False if result else None,
            'pipeline_first_layout_usable':False if result else None,'final_geometry_success':False if result else None,
            'final_layout_usable':False if result else None,'first_position_pass_count':None,'final_position_pass_count':None,'landmark_denominator':5}
        if result and 'first' in result:
            first=result['first'];assert raw_schema==first['raw_first_schema'] and pipeline_schema==first['pipeline_first_schema']
            row['first_geometry_success']=bool(raw_schema and first['geometry_passed'])
            row['pipeline_first_geometry_success']=bool(pipeline_schema and first['geometry_passed'])
            assert row['first_geometry_success']==result['raw_first_geometry_success']
            row['first_renderable_geometry_passed']=first['geometry_passed']
            row['final_geometry_success']=result['status']=='geometry_passed'
            row['postprocess_steps']=result['postprocess_steps']
            row['postprocess_content_audit']=audit_content(first['folder'],result['final_folder'],folder)
            for phase,frame in [('first',first['folder']),('final',result['final_folder'])]:
                frame=Path(frame);render=read(frame/'render/GeneratedScreen.json');gate=read(frame/'STRONG_GATE.json')
                assert render['typechecked'] and not render['pageErrors']
                assert gate['tolerance_pixels']==1 and not gate['content_modified'] and gate['typed_layer_ink_check']
                reviewpath=N/'REVIEWS'/model/f'page-{page}.{phase}.json';review=read(reviewpath)
                fresh=evaluate(frame,page,review['review_bindings']);assert fresh==review,'REVIEW_ARITHMETIC_CHANGED'
                row[phase+'_position_pass_count']=review['position_pass_count']
                row[phase+'_review_file']=str(reviewpath)
                row[phase+'_render']=str(frame/'render/GeneratedScreen.png')
                row[phase+'_layout_usable_observed']=review['layout_usable']
                if phase=='first':
                    row['raw_first_layout_usable']=bool(raw_schema and gate['geometry_check_passed'] and review['layout_usable'])
                    row['pipeline_first_layout_usable']=bool(pipeline_schema and gate['geometry_check_passed'] and review['layout_usable'])
                else:
                    row['final_layout_usable']=bool(gate['geometry_check_passed'] and review['layout_usable'])
                    row['visual_defects']=review['visual_defects']
            a=result['final_alignment'];row['final_exact_text_anchor_diagnostic']={k:a[k] for k in ['matched_labels','source_ocr_labels','mean_center_distance_px','p90_center_distance_px','scope']}
        rows.append(row)
    complete=p['status']=='completed' and len(p['pages'])==6
    counts={key:sum(row.get(key) is True for row in rows) for key in ['raw_first_schema','pipeline_first_schema','first_geometry_success','pipeline_first_geometry_success','raw_first_layout_usable','pipeline_first_layout_usable','final_geometry_success','final_layout_usable']}
    summary={'execution_status':p['status'],'complete_cohort':complete,'full_denominator':6,'terminal_pages':len(p['pages']),
        'observed_initial_stage_count':len(initial_observations),'initial_raw_valid_stages':sum(v['raw_schema_valid'] for v in initial_observations),
        'initial_pipeline_valid_stages':sum(v['pipeline_schema_valid'] for v in initial_observations),
        'counts':counts,'rates':{k:v/6 if complete else None for k,v in counts.items()},'status_counts':dict(collections.Counter(x['status'] for x in rows)),
        'landmark_position_pass_count':sum(r['final_position_pass_count'] or 0 for r in rows),'landmark_full_denominator':30,
        'landmark_reportable_rate':sum(r['final_position_pass_count'] or 0 for r in rows)/30 if complete else None,
        'ledger':ledger,'incomplete_note':None if complete else 'No completed-cohort success-rate estimate; interruption and not-run pages are not generation failures.'}
    return rows,summary

def main():
    hashes=audit_hashes();allrows=[];summaries={}
    for model,dest in [('glm-5.3-flash',R/'glm-5.3-flash'),('deepseek-v4.1-flash',N/'deepseek-v4.1-flash')]:
        rows,s=audit_model(model,dest);allrows+=rows;summaries[model]=s
    assert len(allrows)==12 and len({(x['model'],x['page']) for x in allrows})==12
    rec=read(R/'RECOVERY.json');prefix=(R/'glm-5.3-flash/requests.jsonl').read_bytes()[:rec['ledger_prefix_bytes']]
    import hashlib
    assert hashlib.sha256(prefix).hexdigest()==rec['ledger_prefix_sha256']
    assert prefix==(N/'glm-5.3-flash/requests.jsonl').read_bytes()
    report={'created_utc':now(),'scope':'six fixed development pages per model; fresh shallow and local outputs; borrowed frozen GUIGroup upstream; no independent-test or causal claim',
        'protocol':str(N/'PROTOCOL.json'),'landmarks':str(N/'LANDMARKS.v2.json'),'evaluation_addendum':str(N/'EVALUATION_ADDENDUM.json'),
        'models':summaries,'rows':allrows,'original_scores_unchanged':True,'new_14metric_scores':False,'aggregate_composite_score':None,
        'identity_stop':read(N/'MODEL_IDENTITY_CHECK.json'),'deepseek_resume_requires_user_identity_scope_answer':True,
        'limitations':[
            'Six reused development pages, not an unseen evaluation set; sample too small for a cross-model reliability guarantee.',
            'Five representative landmarks per page do not cover all components; whole-page visual review separately catches large placement/wrapping errors.',
            '177 editor landmark describes source visual editing surface down to620px, but frozen g06 ownership ends584.0278px. Its mismatch is partly a grouping/representation constraint, not solely model output. Original measurement and threshold retained; page also fails independent folder-label geometry and modal-layer review.',
            'Functional-control presence requires corresponding button/input DSL kinds. Decorative icon substitutions are not penalized for artwork, but cannot stand in for missing functional controls.',
            'Exact-text anchor diagnostics include matched/source counts; unmatched labels are not assumed correct. No original14 metrics were recomputed or replaced.'
        ],
        'next_repairs_to_validate_offline':[
            'Reduce schema instruction ambiguity around row/column versus unsupported flexDirection, with unchanged canonical validator and saved-response regression.',
            'Validate shallow row/column topology against source evidence before local generation; page2 g15 uses a horizontal layout for a source vertical card.',
            'Add source-relative text line-count, component box and modal-layer diagnostics; keep boundary checks as a separate necessary condition.',
            'Review177 source grouping and editor/notice overlay ownership as a versioned representation fix; preserve all content and original measurements.'
        ],
        'interpretation':'Boundary pass is not layout fidelity. Missing exact artwork is excluded; layout footprint and functional controls remain evaluated.'}
    save(R/'REPORT.json',report)
    save(R/'FINAL_AUDIT.json',{'created_utc':now(),'hashes':hashes,'ledger_prefix_equal':True,'fixed_rows':12,'all_render_typechecks':True,
        'review_arithmetic_recomputed':True,'thresholds_unchanged':True,'physical_total':sum(v['ledger']['physical_started'] for v in summaries.values()),
        'audit_code_sha256':sha(__file__),'evaluation_code_sha256':sha(Path(__file__).with_name('evaluation.py')),
        'report_sha256':sha(R/'REPORT.json'),'reviews_sha256':{str(f):sha(f) for f in (N/'REVIEWS').rglob('*.json')}})
    print(json.dumps(summaries,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
