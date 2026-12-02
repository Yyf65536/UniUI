"""Offline analysis of existing native artifacts for the frozen 60-page cohort."""
import argparse
import csv
import hashlib
import json
import math
import os
from collections import Counter
from pathlib import Path
from statistics import fmean
from datetime import datetime, timezone

import numpy as np
from PIL import Image, ImageChops, ImageDraw

METRICS = ('ssim_rgb_fullframe_v1', 'ssim_gray_fullframe_v1', 'lpips_alex_v01', 'ms_ssim_rgb', 'mae_rgb_01', 'rmse_rgb_01', 'psnr_rgb_db', 'deltaE2000_pixel_mean', 'deltaE2000_pixel_p95', 'character_multiset_f1', 'exact_line_occurrence_f1', 'soft_line_text_f1', 'text_box_iou_coverage', 'matched_center_distance_diagonal')
PRIMARY = ('ssim_rgb_fullframe_v1', 'lpips_alex_v01', 'text_box_iou_coverage')
ARMS60 = ('arkts_feedback', 'declarui', 'direct', 'initial_transfer', 'rn_transfer')
MAIN = ARMS60[:3]
REVISION = 'mobile-repair3-v22-20261124'
SEED = 20261124
BOOTSTRAPS = 10000


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f'{path.name}.{os.getpid()}.tmp')
    tmp.write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + '\n')
    tmp.replace(path)


def check(condition, message):
    if not condition:
        raise ValueError(message)


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def utc():
    return datetime.now(timezone.utc).isoformat()


def native_rows(root, pages):
    rows = []
    for page in pages:
        for arm in ARMS60:
            file = root / 'pages' / page / arm / 'RESULT.json'
            row = read(file)
            check(str(row['page']) == page and row['arm'] == arm, f'Cell identity mismatch: {file}')
            check(row['status'] in ('success', 'failed'), f'Nonterminal: {file}')
            if row['status'] == 'failed':
                check(row.get('failure_stage'), f'Failed cell lacks stage: {file}')
            if row['status'] == 'success':
                check(row.get('render_folder'), f'Missing capture: {file}')
            rows.append({**row, 'page':page})
    return rows


def image_proof(row, receipt):
    folder = Path(row['render_folder'])
    imgdir = folder / 'render'
    captured = read(imgdir / 'GeneratedScreen.json')
    for filename, key in [('GeneratedScreen.ets', 'source_sha256'), ('app-unsigned.hap', 'hap_sha256'), ('render/GeneratedScreen.png', 'screenshot_sha256')]:
        check(sha(folder / filename) == captured[key], f'File hash drift: {folder / filename}')
    check(sha(receipt['reference']) == receipt['reference_sha256'], 'Reference drift')
    check(captured['typechecked'] and not captured['pageErrors'], f'Incomplete capture: {folder}')
    canvas = tuple(receipt['canvas'])
    with Image.open(imgdir / 'GeneratedScreen.png') as img:
        canonical = img.convert('RGB')
    check(canonical.size == canvas, f'Canonical canvas mismatch: {folder}')
    frames = []
    for i in range(3):
        with Image.open(imgdir / f'full-{i}.png') as img:
            check(img.size == (canvas[0] * 2, canvas[1] * 2), f'Physical dimension mismatch: {folder}')
            frames.append(img.convert('RGB'))
    samples = [img.resize(canvas, Image.Resampling.LANCZOS) for img in frames]
    equal = lambda x,y: ImageChops.difference(x, y).getbbox() is None
    check(equal(canonical, samples[0]), f'First-frame sampling mismatch: {folder}')
    native_stable = all(equal(frames[0], img) for img in frames[1:])
    sample_stable = all(equal(canonical, img) for img in samples[1:])
    check(native_stable == captured['stable_native_fullscreen'] and sample_stable == captured['stable'], f'Stability receipt mismatch: {folder}')
    return {'page':row['page'], 'arm':row['arm'], 'canonical':str(imgdir/'GeneratedScreen.png'), 'canonical_sha256':captured['screenshot_sha256'], 'source_sha256':captured['source_sha256'], 'hap_sha256':captured['hap_sha256'], 'full_frame_sha256':[sha(imgdir/f'full-{i}.png') for i in range(3)], 'native_stable':native_stable, 'canonical_stable':sample_stable}


def prepare(root, pages, score=True):
    sources = read(root/'SOURCES.json')
    rows = native_rows(root, pages)
    proofs = [image_proof(r, sources[r['page']]['receipt']) for r in rows if r.get('render_folder')]
    out = root/'postrun60'
    save(out/'NATIVE_PROOFS.json', proofs)
    sheets = out/'review'; sheets.mkdir(exist_ok=True)
    by = {(r['page'], r['arm']):r for r in rows}
    for start in range(0,len(pages),3):
        subset = pages[start:start+3]
        sheet = Image.new('RGB',(6*226,30+len(subset)*500),'white')
        draw=ImageDraw.Draw(sheet)
        for c, arm in enumerate(('Reference',*ARMS60)):
            draw.text((c*226+2,7),arm,fill='black')
            for i,p in enumerate(subset):
                top=32+500*i
                row = by.get((p,arm),{})
                path = (sources[p]['receipt']['reference'] if c==0 else Path(row['render_folder'])/'render/GeneratedScreen.png' if row.get('render_folder') else None)
                draw.text((c*226+2,top),f'page {p}'+(' - no PNG' if not path else ''),fill='black')
                if path:
                    with Image.open(path) as img:
                        pic=img.convert('RGB');pic.thumbnail((222,470),Image.Resampling.LANCZOS)
                        sheet.paste(pic,(c*226,top+22))
        sheet.save(sheets/f'set-{start//3+1:02d}.png')
    template=[{'page':p['page'],'arm':p['arm'],'canonical_sha256':p['canonical_sha256'],'correct_target':None,'note':''} for p in proofs]
    save(sheets/'TEMPLATE.json', {'reviewer':'','rows':template})
    if not score:
        return
    manifest=out/'METRIC_MANIFEST.json'
    data={'sources':str(root/'SOURCES.json'),'rows':rows}
    if manifest.exists():
        check(read(manifest)==data, 'Metric manifest drift. Archive prior postrun60 before reevaluation.')
    else:
        save(manifest,data)
    if (out/'metrics/RESULTS.json').exists():
        return
    # Original evaluator creates dest exclusively. Use a fresh attempt if interrupted.
    from paper_pipeline_v1_1.metrics import run
    attempt=out/('metric-attempt-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%f'))
    run(manifest, attempt)
    attempt.rename(out/'metrics')


def approved_reviews(out, proofs):
    approved=read(out/'review/DECISIONS.json')
    check(isinstance(approved.get('reviewer'),str) and approved['reviewer'].strip(),'Record reviewer identity or agent role')
    review={(str(r['page']),r['arm']):r for r in approved['rows']}
    expected={(p['page'],p['arm']):p for p in proofs}
    check(len(review)==len(approved['rows'])==len(expected) and review.keys()==expected.keys(),'Incomplete or duplicate target identity review')
    for key,decision in review.items():
        check(decision['canonical_sha256']==expected[key]['canonical_sha256'], f'Stale identity decision: {key}')
        check(type(decision.get('correct_target')) is bool, f'Unreviewed: {key}')
        if not decision['correct_target']:
            check(decision.get('note','').strip(), f'Describe identity failure: {key}')
    return review


def aggregate(rows, arms, pages, with_ci=False):
    index={(r['page'],r['arm']):r for r in rows}
    common=[p for p in pages if all(index[p,a]['status']=='success' and index[p,a].get('metrics') for a in arms)]
    table={}
    for m in METRICS:
        valid=[p for p in common if all(finite(index[p,a]['metrics'].get(m)) for a in arms)]
        cols={a:[index[p,a]['metrics'][m] for p in valid] for a in arms}
        rec={'n':len(valid),'pages':valid,'means':{a:fmean(v) if v else None for a,v in cols.items()},'paired':{}}
        if valid:
            for a in arms[1:]:
                deltas=np.array(cols[arms[0]],dtype=float)-np.array(cols[a],dtype=float)
                pair={'delta_first_minus_second':float(deltas.mean())}
                if with_ci and m in PRIMARY:
                    rng=np.random.default_rng(SEED)
                    samples=rng.choice(deltas,size=(BOOTSTRAPS,len(valid)),replace=True).mean(axis=1)
                    pair['pointwise_95_percentile']=[float(x) for x in np.quantile(samples,[.025,.975])]
                rec['paired'][a]=pair
        table[m]=rec
    return table


def historical(repo):
    paths={'Flutter':repo/'outputs'/REVISION/'flutter60/COMPARISON_ROWS.json','RN-Web':repo/'outputs'/REVISION/'rn60/COMPARISON_ROWS.json'}
    aliases={'flutter_feedback':'arkts_feedback','full':'arkts_feedback','image_only':'direct','no_visual_feedback':'initial_transfer'}
    tables={}
    for backend,path in paths.items():
        raw=read(path);rows=raw['rows'] if isinstance(raw,dict) else raw
        tables[backend]=[{**r,'page':str(r['page']),'arm':aliases.get(r['arm'],r['arm']),'original_arm':r['arm']} for r in rows]
    return tables,{key:{'file':str(path),'sha256':sha(path)} for key,path in paths.items()}


def count_execution(rows, backend):
    table={}
    for arm in sorted({r['arm'] for r in rows}):
        rs=[r for r in rows if r['arm']==arm]
        stages=Counter(r.get('failure_stage') or 'unclassified_in_historical_row' for r in rs if r['status']!='success')
        # Flutter's historical capture failures were included in a compiled Android APK.
        built=None if backend=='RN-Web' else sum(bool(r.get('build_success') or (backend=='Flutter' and (r['status']=='success' or r.get('failure_stage')=='native_capture'))) for r in rs)
        table[arm]={'planned':len(rs),'built':built,'png':sum(bool(r.get('render_folder')) for r in rs),'target_success':sum(r['status']=='success' for r in rs),'failure_stages':dict(stages),'all_available':{}}
        for m in METRICS:
            vals=[r['metrics'][m] for r in rs if r.get('metrics') and finite(r['metrics'].get(m))]
            table[arm]['all_available'][m]={'n':len(vals),'mean':fmean(vals) if vals else None}
    return table


def exact_transfer(rows,pages):
    ix={b:{(r['page'],r['arm']):r for r in rs} for b,rs in rows.items()}
    results=[]
    for arm,rn_arm in [('initial_transfer','initial_transfer'),('rn_transfer','arkts_feedback')]:
        for p in pages:
            candidates={b:ix[b][p,rn_arm if b=='RN-Web' else arm] for b in rows}
            dsl={}
            for b,r in candidates.items():
                if r.get('render_folder'):
                    folder=Path(r.get('dynamic_folder') or r['render_folder']);file=folder/'unified-dsl.json'
                    dsl[b]=read(file)
            if dsl:
                check(all(d==next(iter(dsl.values())) for d in dsl.values()),f'Shared DSL mismatch: {p}/{arm}')
            results.append({'page':p,'arm':arm,'verified_backends':list(dsl),'canonical_dsl_sha256':hashlib.sha256(json.dumps(next(iter(dsl.values())),ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest() if dsl else None,'backend_rows':{b:{'status':r['status'],'metrics':r.get('metrics')} for b,r in candidates.items()}})
    return results


def ledger(root):
    events=[json.loads(line) for line in (root/'ALL_REQUESTS.jsonl').read_text().splitlines() if line.strip()]
    starts={};ends={};active=set();peak=0
    for e in events:
        rid=e['request_id']
        if e['event']=='started':
            check(rid not in starts,'Duplicate request start');starts[rid]=e;active.add(rid);peak=max(peak,len(active))
        elif e['event'] in ('completed','failed'):
            check(rid in active and rid not in ends,'Unmatched request closure');ends[rid]=e;active.remove(rid)
    check(not active,'Open requests remain')
    protocol=read(root/'PROTOCOL.json')
    official=read(root/'OFFICIAL_PROTOCOL.json')
    limits=protocol['time_window']
    def ts(value):
        return datetime.fromisoformat(value.replace('Z','+00:00'))
    for event in starts.values():
        check(ts(limits['start'])<=ts(event['timestamp_utc'])<ts(limits['end']), 'Request outside frozen dispatch window')
        check(event['endpoint']==official['endpoint'] and event['wire_model']==official['wire_model'], 'Supplier or model mismatch')
    for event in ends.values():
        if event['event']=='completed':
            check(event.get('response_model')==official['expected_response_model'], 'Returned model mismatch')
    check(peak<=protocol['max_concurrency'] and len(starts)<=protocol['physical_cap'], 'Physical call budget or concurrency exceeded')
    check(len({(r['client_folder'],r['logical_call']) for r in starts.values()})<=protocol['logical_cap'], 'Logical cap exceeded')
    return {'physical':len(starts),'logical':len({(r['client_folder'],r['logical_call']) for r in starts.values()}),'peak_concurrency':peak,'closed':len(ends),'transport_failures':sum(e['event']=='failed' for e in ends.values()),'response_models':dict(Counter(e.get('response_model') for e in ends.values() if e.get('response_model'))),'input_tokens_known':sum((e.get('usage') or {}).get('input_tokens',0) for e in ends.values()),'output_tokens_known':sum((e.get('usage') or {}).get('output_tokens',0) for e in ends.values()),'usage_unavailable':sum(not e.get('usage') for e in ends.values()),'actual_invoice':None}


def finalize(root, repo, pages):
    out=root/'postrun60';rows=native_rows(root,pages);sources=read(root/'SOURCES.json');proofs=[image_proof(r,sources[r['page']]['receipt']) for r in rows if r.get('render_folder')]
    check(read(out/'NATIVE_PROOFS.json')==proofs,'Native artifacts changed after review began')
    decisions=approved_reviews(out,proofs)
    metric_doc=read(out/'metrics/RESULTS.json');scored=metric_doc['rows']
    check(len(scored)==len(rows),'Wrong number of metric rows')
    check(read(out/'METRIC_MANIFEST.json')['rows']==rows,'Cell state changed after metrics')
    check(len({(r['page'],r['arm']) for r in scored})==len(rows),'Duplicate metric cells')
    pix={(p['page'],p['arm']):p for p in proofs};ark=[]
    for r in scored:
        key=(r['page'],r['arm']);r=dict(r)
        if r.get('render_folder'):
            check(r['image_sha256']==pix[key]['canonical_sha256'] and set(r['metrics'])==set(METRICS),'Scored image mismatch')
            if not decisions[key]['correct_target']:
                r.update(status='failed',failure_stage='target_identity',identity_note=decisions[key]['note'])
        ark.append(r)
    protocol=read(root/'PROTOCOL.json')
    check(all(sha(path)==digest for path,digest in protocol['input_bindings'].items()),'Frozen protocol inputs drifted')
    original=read(repo/'outputs'/REVISION/'SOURCES.json')
    for page in pages:
        saved=original[page]['receipt'];current=sources[page]['receipt']
        for key in ('reference_sha256','native_content_sha256','source_sha256','canvas','crop_xyxy','transform'):
            check(saved[key]==current[key],f'Flutter and ArkTS source references differ on {page} at {key}')
    history,bindings=historical(repo)
    allrows={'ArkTS':ark,**history}
    for b,rs in allrows.items():
        expected={(p,a) for p in pages for a in (ARMS60 if b!='RN-Web' else ('arkts_feedback','direct','declarui','initial_transfer'))}
        check(len(rs)==len(expected) and {(r['page'],r['arm']) for r in rs}==expected,f'Coverage mismatch {b}')
    proto=read(out/'metrics/PROTOCOL.json');check(all(sha(p)==h for p,h in proto['inputs'].items()),'Frozen metric-input drift')
    common_tables={b:aggregate(rs,MAIN,pages,True) for b,rs in allrows.items()}
    shared=[p for p in pages if all(any(r['arm']==a and r['page']==p and r['status']=='success' for r in allrows[b]) for b in ('ArkTS','Flutter') for a in MAIN)]
    # Pool backend+arm names to require finite values across all six methods for each metric.
    six=[{**r,'arm':b+'_'+r['arm']} for b in ('ArkTS','Flutter') for r in allrows[b] if r['arm'] in MAIN]
    six_table=aggregate(six,[b+'_'+a for b in ('ArkTS','Flutter') for a in MAIN],shared)
    exec_rows={b:count_execution(rs,b) for b,rs in allrows.items()}
    paired={b:{a:aggregate(rs,['arkts_feedback',a],pages,True) for a in ('initial_transfer','rn_transfer')} for b,rs in allrows.items() if b!='RN-Web'}
    transfer=exact_transfer(allrows,pages);transfer_stats={}
    for arm in ('initial_transfer','rn_transfer'):
        cohort=[r for r in transfer if r['arm']==arm and len(r['verified_backends'])==3];transfer_stats[arm]={}
        for m in METRICS:
            valid=[r for r in cohort if all(x['status']=='success' and finite(x['metrics'].get(m)) for x in r['backend_rows'].values())]
            transfer_stats[arm][m]={'pages':[r['page'] for r in valid],'n':len(valid),'means':{b:fmean(r['backend_rows'][b]['metrics'][m] for r in valid) if valid else None for b in allrows}}
    save(out/'EXACT_TRANSFER.json',{'rows':transfer,'summary':transfer_stats})
    summary={'historical_bindings':bindings,'execution':exec_rows,'within_backend_common':common_tables,'same_six_common':six_table,'native_feedback_ablation':paired,'exact_transfer_summary':transfer_stats,'paired_bootstrap':{'n':BOOTSTRAPS,'seed':SEED,'unit':'page','interval':'pointwise percentile 95% conditional on successful evaluable renders'},'ledger':ledger(root),'stable_native_count':sum(p['native_stable'] for p in proofs),'native_render_count':len(proofs)}
    summary['geometry_arkts_native_feedback']={'successful_targets':sum(r['status']=='success' for r in ark if r['arm']=='arkts_feedback'), 'strict_pass':sum(r.get('strict_geometry_pass') is True for r in ark if r['arm']=='arkts_feedback' and r['status']=='success')}
    summary['incremental_cost_basis']='Original provider ledgers and known tokens; reused upstream generation excluded. Actual invoice unknown.'
    summary['frozen_inputs_checked']=len(protocol['input_bindings'])
    save(out/'SUMMARY.json',summary)
    with (out/'PER_PAGE.csv').open('w',newline='') as stream:
        w=csv.writer(stream);w.writerow(['backend','page','method','status','failure_stage','render_folder',*METRICS]);
        for b,rs in allrows.items():
            for r in rs:w.writerow([b,r['page'],r.get('original_arm',r['arm']),r['status'],r.get('failure_stage'),r.get('render_folder'),*[(r.get('metrics') or {}).get(m) for m in METRICS]])
    lines=['# 原生目标实验结果','', '各端均对原始设计图评分。图像与文本的分母按共同成功页、指标有效性分别计算。','', '|后端|配置|计划|构建|原生/网页截图|目标成功|','|---|---|---:|---:|---:|---:|']
    for b,ss in exec_rows.items():
        for a,x in ss.items():lines.append(f"|{b}|{a.replace('arkts_feedback','native_feedback')}|{x['planned']}|{x['built'] if x['built'] is not None else '—'}|{x['png']}|{x['target_success']}|")
    lines.extend(['','|后端|方法|图像n|RGB SSIM ↑|LPIPS ↓|文本n|文本框IoU ↑|','|---|---|---:|---:|---:|---:|---:|'])
    fmt=lambda val:'—' if val is None else f'{val:.4f}'
    for b,table in common_tables.items():
        for a in MAIN:
            s,l,t=[table[m] for m in PRIMARY];lines.append(f"|{b}|{a.replace('arkts_feedback','native_feedback')}|{s['n']}|{fmt(s['means'][a])}|{fmt(l['means'][a])}|{t['n']}|{fmt(t['means'][a])}|")
    lines+=['','|后端|反馈−对照|主指标|配对n|平均差|95%页配对区间|','|---|---|---|---:|---:|---|']
    for b,table in common_tables.items():
        for a in ['declarui','direct']:
            for metric in PRIMARY:
                stat=table[metric];pair=stat['paired'].get(a,{});ci=pair.get('pointwise_95_percentile')
                lines.append(f"|{b}|{a}|{metric}|{stat['n']}|{fmt(pair.get('delta_first_minus_second'))}|{' / '.join(fmt(v) for v in ci) if ci else '—'}|")
    lines+=['','|后端|反馈−对照|Δ SSIM / n|Δ LPIPS / n|Δ文本框IoU / n|','|---|---|---|---|---|']
    for b,arms in paired.items():
        for name,table in arms.items():
            values=[fmt(table[k]['paired'].get(name,{}).get('delta_first_minus_second'))+' / '+str(table[k]['n']) for k in PRIMARY]
            lines.append('|'+b+'|'+name+'|'+'|'.join(values)+'|')
    lines+=['','|同一表示|指标|三端共同有效n|RN-Web|Flutter|ArkTS|','|---|---|---:|---:|---:|---:|']
    for arm,metrics in transfer_stats.items():
        for k in PRIMARY:
            stat=metrics[k];lines.append('|'+arm+'|'+k+'|'+str(stat['n'])+'|'+'|'.join(fmt(stat['means'][b]) for b in ('RN-Web','Flutter','ArkTS'))+'|')
    lines.extend(['','原始错误目标截图计入全部可用图像均值，目标成功比较按独立目标审查决定。双方交集、120份表示的实际可比数、每个指标的有效页号、95%页配对区间和消融差值在 SUMMARY.json。目标页截图核查只覆盖静态重建；交互正确性、端到端等成本和普适泛化需要其他证据。'])
    (out/'RQ2_TABLES.md').write_text('\n'.join(lines)+'\n')
    save(out/'AUDIT.json',{'passed':True,'planned_arkts':len(rows),'verified_native_artifact_sets':len(proofs),'identity_decisions':len(decisions),'identity_failures':sum(not r['correct_target'] for r in decisions.values()),'metrics_per_available_image':14,'metric_arithmetic_checks':metric_doc['independent_pixel_arithmetic_checks'],'summary_sha256':sha(out/'SUMMARY.json'),'review_sha256':sha(out/'review/DECISIONS.json'),'reviewer':read(out/'review/DECISIONS.json')['reviewer'],'historical_bindings':bindings,'completed':utc(),'scope':'Offline audit by script of local artifacts and per-page arithmetic; manual/agent target review recorded separately.'})


def selftest(repo):
    histories,_=historical(repo);pages=sorted({r['page'] for r in histories['Flutter']},key=int)
    check(len(pages)==60,'Flutter cohort mismatch')
    for b,expected in [('Flutter',(56,55,.7617)),('RN-Web',(38,37,.7535))]:
        table=aggregate(histories[b],MAIN,pages,True);s,l,t=[table[m] for m in PRIMARY]
        check((s['n'],t['n'])==expected[:2] and abs(s['means']['arkts_feedback']-expected[2])<.000051,'Published common set mismatch')
    counts=count_execution(histories['Flutter'],'Flutter');check([counts[a]['built'] for a in MAIN]==[60,60,59] and [counts[a]['target_success'] for a in MAIN]==[60,58,57],'Flutter stage reconciliation failed')
    transfer=exact_transfer(histories,pages);check(len(transfer)==120,'Shared representations incomplete')
    pilot=repo.parent.parent/'arkts20-native-20261124';pilotrows=read(pilot/'metrics/RESULTS.json')['rows'];src=read(pilot/'SOURCES.json');audit=read(pilot/'DELIVERY_AUDIT.json');proofs=[image_proof(r,src[r['page']]['receipt']) for r in pilotrows]
    check(len(proofs)==100 and sum(p['native_stable'] for p in proofs)==audit['stable_native_three_shots']==99,'Native pixel replay failed')
    print('PASS historical Flutter/RN 60 common/finite counts, first-stage accounting, 120 shared representations, native calibration 100 first-frame/three-frame arithmetic')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['selftest','prepare','sheets','finalize'])
    parser.add_argument('--repo',type=Path,default=Path('$EXPERIMENT_REPO'))
    args=parser.parse_args()
    if args.action=='selftest':selftest(args.repo);return
    from common import N,REPO,PAGES
    pages=list(map(str,PAGES));check(len(set(pages))==len(pages)==60,'Expected frozen 60 pages')
    if args.action=='finalize':finalize(N,REPO,pages)
    else:prepare(N,pages,score=args.action=='prepare')

if __name__=='__main__':main()
