"""Source-bound G x C interventions, not page-specific quality optimization."""
from copy import deepcopy
from pathlib import Path
import base64,json
from viewport_v4.common import ROOT,read,save,sha
from viewport_v4.live import ocr_evidence
from viewport_v8.source_advance_evidence_v1 import source_binding
from .method_v11 import build as original_build,decode,enable_typography

BASE=ROOT/'outputs/html20-v6-inputs-20261110/generation-evidence/SOURCES.json'


def ungroup(case,folder):
    """Remove explicit functional ownership and shallow decomposition.

    C remains a separate factor: original detail crops can still be supplied as
    unlabeled visual evidence. This removes explicit grouping, not every trace
    of the upstream grouping computation or its cost.
    """
    folder.mkdir(parents=True,exist_ok=False);c=deepcopy(case);entry=c['entry'];w,h=entry['receipt']['canvas'];box=[0,0,w,h]
    owned={r['source_ocr_id'] for rows in ocr_evidence(entry).values() for r in rows}
    ocr=read(entry['review']['ocr_path']);oldtexts=ocr['texts'];ocr['texts']=[t for t in oldtexts if t['id'] in owned]
    of=folder/'source-ocr.json';save(of,ocr);entry['review'].update(ocr_path=str(of),ocr_sha256=sha(of))
    group=dict(id='g01',name='Page',description='Entire application page, with no prescribed functional partition.',
               native_box=box,box=box,core_box=box,native_core_box=box,region_rule='ablation: one whole-page ownership frame')
    entry['preflight']=dict(valid=True,groups=[group],canvas=[w,h],topology=dict(flow=dict(kind='group',id='g01',box=box,core_box=box),layers=[]))
    oldsh=read(case['shallow']);sh=dict(schema=oldsh['schema'],background=oldsh['background'],groups=[dict(id='g01',component='WholePage',role='complete application page',layout='column')])
    sf=folder/'shallow.json';save(sf,sh);c['shallow']=str(sf)
    evidence=read(case['source_advances']);byid={r['source_ocr_id']:r for rows in evidence['groups'].values() for r in rows}
    expected=[r for r in ocr_evidence(entry)['g01'] if r['text'].strip() and '\n' not in r['text'] and '\r' not in r['text']]
    assert all(r['source_ocr_id'] in byid for r in expected)
    evidence['binding']=source_binding(entry);evidence['groups']={'g01':[byid[r['source_ocr_id']] for r in expected]}
    ef=folder/'source-advances.json';save(ef,evidence);c['source_advances']=str(ef)
    font={k:v for ledger in case['ledger'].values() for k,v in ledger['font_hypotheses'].items()}
    starts=[]
    for r in ocr_evidence(entry)['g01']:
        b=r['canonical_box'];starts.append(dict(x=b[0],max_line_width=b[2]-b[0],ocr_ids=[r['source_ocr_id']]))
    surfaces=[dict(r,local_box=r['box'],intersection_fraction=1.0) for r in case['source_rectangles']]
    c['ledger']={'g01':dict(ownership_xyxy=box,content_envelope_xyxy=box,source_text_starts=starts,source_surfaces=surfaces,font_hypotheses=font)}
    c['tracks']={'g01':dict(surface_columns=['left','top','right','bottom','fill','flat_color_fraction'],surfaces=[[*r['box'],r['color'],r['flat_color_fraction']] for r in case['source_rectangles']])}
    c['crops']={'g01':entry['receipt']['reference']};c['detail_crops']=list(case['crops'].values());c['explicit_grouping']=False
    assert {r['source_ocr_id'] for r in ocr_evidence(entry)['g01']}==owned
    save(folder/'INTERVENTION.json',dict(explicit_grouping=False,original_group_count=len(case['entry']['preflight']['groups']),new_group_count=1,
        same_dsl_eligible_ocr_ids=sorted(owned),omitted_raw_rows_already_outside_original_dsl_scope=[t['id'] for t in oldtexts if t['id'] not in owned],
        no_generated_output_input=True,detail_crops_unchanged=True))
    return c


def build(model,case,group,arm,repair=None,preview=None):
    body,images,shallow=original_build(model,case,group,arm,repair,preview)
    # Rebuild the image block sequence explicitly, leaving all evidence/schema
    # and optional correction text byte-identical to this case's initial build.
    blocks=body['input'][0]['content'];texts=[b for b in blocks if b['type']=='input_text' and not any(b['text']==i['label'] for i in images)]
    chosen=[('source viewport',Path(case['entry']['receipt']['reference']))]
    if case.get('crop_enabled',True):
        if case.get('explicit_grouping',True):chosen.append((group['id']+' source crop',Path(case['crops'][group['id']])))
        else:chosen += [('source detail '+str(i+1),Path(f)) for i,f in enumerate(case['detail_crops'])]
    if preview is not None:chosen.append(('current generated preview, NOT the reference',Path(preview)))
    content=[texts[0]];bindings=[]
    for label,f in chosen:
        content.extend([dict(type='input_text',text=label),dict(type='input_image',detail='high',image_url='data:image/png;base64,'+base64.b64encode(f.read_bytes()).decode())])
        bindings.append(dict(label=label,path=str(f),sha256=sha(f)))
    content.extend(texts[1:]);body['input'][0]['content']=content
    return body,bindings,shallow


def prepare_inputs(output,grouping,crops):
    output.mkdir(parents=True,exist_ok=False);cases=read(BASE);result={}
    for page,case in cases.items():
        c=deepcopy(case) if grouping else ungroup(case,output/page)
        c.update(explicit_grouping=grouping,crop_enabled=crops);result[page]=c
    dest=output/'generation-evidence';dest.mkdir();save(dest/'SOURCES.json',result)
    files={str(BASE):sha(BASE)}
    original=read(BASE.parent/'BINDINGS.json');files.update(original)
    for f in output.rglob('*.json'):files[str(f)]=sha(f)
    for name in ['ablation_inputs_v1.py','ablation_factorial_v1.py','length_policy_v1.py','length_client_v1.py','length_transport_v1.py']:
        f=Path(__file__).with_name(name);files[str(f)]=sha(f)
    save(dest/'BINDINGS.json',files);save(output/'COHORT.json',dict(pages=list(cases),source_cohort=str(ROOT/'outputs/html20-v6-inputs-20261110/COHORT.json'),grouping=grouping,crops=crops))
    save(output/'READY.json',dict(status='prepared_offline_only',new_api_calls=0))
