"""Public source recovery and identical source-only preparation in fixed batches."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime,timezone
from pathlib import Path
import argparse,json,re,subprocess
from PIL import Image
from viewport_v4.live import ocr_evidence
from viewport_v8 import source_advance_evidence_v3 as advances
from paper_pipeline_html_v1 import generation_evidence as evidence
from html_generation_v5.prepare_fonts_v6 import run as font_extension
from html50_deepseek_v1 import prepare as old_prepare,source_recovery as recovery
from html50_deepseek_v1.coverage import improve
from .common import *


def parse_group(text):
    stripped=text.strip();wrapper=None;tail=''
    if stripped.startswith('```'):
        m=re.fullmatch(r'```(?:json)?\s*([\s\S]*?)\s*```([\s\S]*)',stripped,re.I)
        assert m and '```' not in m.group(2),'AMBIGUOUS_GROUP_WRAPPER'
        stripped=m.group(1);tail=m.group(2);wrapper='single_json_fence'
    duplicate_identical=[]
    def pairs(items):
        out={}
        for k,v in items:
            if k in out:
                assert out[k]==v,'AMBIGUOUS_DUPLICATE_SOURCE_GROUP_KEY'
                duplicate_identical.append(dict(key=k,value=v))
            out[k]=v
        return out
    value=json.loads(stripped,object_pairs_hook=pairs)
    assert isinstance(value,list) and value and all(isinstance(x,dict) and {'name','boundingBox'}<=set(x) for x in value)
    return value,dict(wrapper=wrapper,trailing_text_preserved_but_not_executed=tail,identical_duplicate_keys=duplicate_identical,semantic_values_changed=False)


def recover_all():
    OUT.mkdir(exist_ok=True)
    for n in ['clean-sources','normalized-groups','parsed-groups','source-audit','batches']:(OUT/n).mkdir(exist_ok=True)
    decision=read(OUT/'ANALYSIS50.json');assert decision['status']=='expansion_supported'
    images=sorted((p for p in (DATA/'d2c').glob('*.png') if p.stem.isdigit()),key=lambda p:int(p.stem));assert len(images)==484
    old=read(OLD/'COHORT.json');retained={r['page']:r for r in old['selected']}
    inventory=[]
    for index,f in enumerate(images,1):
        page=f.stem;group=DATA/'group'/f'{page}.json';uied=DATA/'uied'/f'{page}.json'
        with Image.open(f) as im:canvas=list(im.size)
        inventory.append(dict(index=index,page=page,source=str(f),source_sha256=sha(f),canvas=canvas,
            grouping=str(group),grouping_sha256=sha(group),uied=str(uied),uied_sha256=sha(uied)))
    save_once(OUT/'INVENTORY.json',dict(pages=[r['page'] for r in inventory],rows=inventory,dataset_size=484,numeric_order=True,no_exclusions=True))
    recovery.OUT=OUT
    def one(row):
        page=row['page'];audit=OUT/'source-audit'/f'{page}.json'
        if audit.exists():return read(audit)
        if page in retained:
            result=dict(status='retained_source',row=retained[page],inherited_from=str(OLD/'COHORT.json'))
        else:
            parsed,wrapper=parse_group(Path(row['grouping']).read_text());pf=OUT/'parsed-groups'/f'{page}.json';save_once(pf,parsed)
            try:
                g=recovery.normalize_grouping(dict(row,grouping=str(pf),grouping_sha256=sha(pf)))
            except (ValueError,AssertionError,KeyError) as error:
                # Retain unsupported source contracts in the denominator. Raw
                # controls still receive native OCR/UIED; no page is replaced.
                g=dict(normalized=str(pf),normalized_sha256=sha(pf),original_count=len(parsed),
                    normalized_count=len(parsed),status='source_contract_failed',reason=type(error).__name__+':'+str(error))
            rec=recovery.recover(row)
            revised=dict(row,historical_source=row['source'],historical_source_sha256=row['source_sha256'],
                source=rec['clean_file'],source_sha256=rec['clean_sha256'],original_grouping=row['grouping'],
                original_grouping_sha256=row['grouping_sha256'],grouping=g['normalized'],grouping_sha256=g['normalized_sha256'])
            result=dict(status='recovered',row=revised,source_recovery=rec,group_normalization=g,group_wrapper=wrapper)
        save(audit,result);print('RECOVERED',page,result['status'],flush=True);return result
    with ThreadPoolExecutor(max_workers=4) as pool:audits=list(pool.map(one,inventory))
    rows=[a['row'] for a in audits];remaining=[r['page'] for r in rows if r['page'] not in retained]
    cohort=dict(status='frozen_before_expansion_calls',models=[MODEL],pages=[r['page'] for r in rows],selected=rows,
        retained_pages=list(retained),new_pages=remaining,dataset_size=484,reference_html_consumed=False,
        source_revision=recovery.REVISION,source_policy='Pinned clean public PNGs, native dimensions; identical pixels for all arms. Historical files preserved.',
        grouping_policy='Same minimal-overlap clustering and source-only OCR ownership policy as first50. Unwrap existing JSON fences only; retain transcript tail in source audit, never execute or include it as instruction.',
        evaluation_scope='HTML only; no RN compilation/rendering or native compatibility gate.',
        authorization='User2026-11-11 requests all evaluation metrics and, if encouraging, all dataset with DeepSeek; subsequent instruction limits this dataset to HTML.',
        development_status='First50 already used for development; remaining434 may include prior source exposure. Do not claim an unseen test set.',
        batches=[remaining[i:i+16] for i in range(0,len(remaining),16)])
    save_once(OUT/'COHORT.json',cohort)
    eval_cases={r['page']:dict(entry=dict(receipt=dict(page=r['page'],reference=r['source'],reference_sha256=r['source_sha256'],canvas=r['canvas']))) for r in rows}
    save_once(OUT/'EVALUATION_CASES.json',eval_cases)
    save_once(OUT/'REPORT_PROTOCOL.json',dict(status='aggregation_only_not_generation_authorization',models=[MODEL],pages=cohort['pages'],sources=str(OUT/'EVALUATION_CASES.json')))
    modelroot=OUT/MODEL;modelroot.mkdir(exist_ok=True)
    for page in retained:
        link=modelroot/f'page-{page}'
        if not link.exists():link.symlink_to(OLD/MODEL/f'page-{page}',target_is_directory=True)
    save(OUT/'SOURCE_RECOVERY_SUMMARY.json',dict(total=484,retained=50,new=434,
        wrappers_removed=sum(bool(a.get('group_wrapper',{}).get('wrapper')) for a in audits),
        transcript_tails_preserved=sum(bool(a.get('group_wrapper',{}).get('trailing_text_preserved_but_not_executed')) for a in audits),
        changed_source_ids=[a['row']['page'] for a in audits if a.get('source_recovery',{}).get('same_pixels') is False],
        all_source_ids_preserved=True,new_api_calls=0))
    print('COHORT_FROZEN',484,'remaining',len(remaining),flush=True)


def batch(index):
    cohort=read(OUT/'COHORT.json');pages=cohort['batches'][index];rows={r['page']:r for r in cohort['selected']}
    dest=OUT/'batches'/f'{index:03d}';dest.mkdir(exist_ok=True)
    if (dest/'PREPARED.json').exists():return
    old_prepare.OUT=dest;binary=OLD/'source-ocr';assert binary.exists()
    with ThreadPoolExecutor(max_workers=2) as pool:prepared=list(pool.map(lambda p:old_prepare.source_one(rows[p],binary),pages))
    sources={};plans={};coverage=[]
    for value in prepared:
        page=value['page'];plans[page]=dict(shallow=value.get('fixture_shallow'))
        if value['status']!='prepared':continue
        folder=dest/'coverage'/page;folder.mkdir(parents=True,exist_ok=True)
        entry,proof=improve(value['entry']);save(folder/'COVERAGE.json',proof);save(folder/'ENTRY.json',entry)
        task=folder/'TASKS.json';measured=folder/'MEASURED.json';save(task,advances.inputs(entry))
        if not measured.exists():subprocess.run([NODE,str(ROOT/'research/viewport_v8/measure_text_advance_v1.cjs'),str(task),str(measured)],check=True,capture_output=True,timeout=180)
        m=read(measured);ef=folder/'source_advances.json';save(ef,advances.assemble(entry,m['rows'],m['browser_version']))
        advances.validated_chunk(entry,entry['preflight']['groups'],read(ef));sources[page]=dict(entry=entry,source_advances=str(ef));coverage.append(dict(page=page,**proof))
    save_once(dest/'SOURCES.json',sources);save_once(dest/'PROTOCOL.json',dict(status='offline_fixtures',cases=plans))
    save_once(dest/'RAW_INPUTS.json',{v['page']:read(v['raw_input']) for v in prepared})
    save_once(dest/'COHORT.json',dict(pages=list(sources)))
    evidence.SOURCE=evidence.PREVIOUS=dest;ge=dest/'generation-evidence'
    if not ge.exists():evidence.prepare(ge,NODE)
    fonts=dest/'fonts'
    if not fonts.exists():font_extension(dest,fonts,NODE)
    save_once(dest/'COVERAGE_AUDIT.json',dict(rows=coverage,full_coverage_claim=all(not p['unresolved'] for p in coverage),new_api_calls=0))
    save_once(dest/'PREPARED.json',dict(status='prepared',pages=pages,valid_source_pages=list(sources),
        source_failures=[v for v in prepared if v['status']!='prepared'],sources=str(fonts/'generation-evidence/SOURCES.json'),
        raw_inputs=str(dest/'RAW_INPUTS.json'),new_api_calls=0))
    print('BATCH_PREPARED',index,len(pages),len(sources),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('operation',choices=['recover','batch']);parser.add_argument('--index',type=int);a=parser.parse_args()
    recover_all() if a.operation=='recover' else batch(a.index)
