"""Recover clean public source pixels without modifying the historical library."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
import hashlib,json,time,urllib.request
import numpy as np
from PIL import Image
from viewport_v4.common import ROOT,read,save,sha
from viewport_v2.dsl import groups_native
from viewport_v4.topology import flow
from . import prepare as source_prepare

OLD=source_prepare.OUT
OUT=ROOT/'outputs/html50-deepseek-v2-20261111'
REVISION='e2f61f6e9d9b5ee201b81d8e0ae4d37aa13f8f25'


def recover(row):
    page=row['page'];dest=OUT/'clean-sources'/f'{page}.png';url=f'https://huggingface.co/datasets/SALT-NLP/Design2Code/resolve/{REVISION}/{page}.png'
    attempts=[]
    if not dest.exists():
        for attempt in range(1,4):
            try:
                data=urllib.request.urlopen(url,timeout=30).read();assert data.startswith(b'\x89PNG')
                dest.write_bytes(data);break
            except Exception as error:
                attempts.append(dict(attempt=attempt,error=type(error).__name__+':'+str(error)))
                if attempt==3:raise
                time.sleep(attempt*2)
    original=np.asarray(Image.open(row['source']).convert('RGB'))
    clean=np.asarray(Image.open(dest).convert('RGB'));assert original.shape==clean.shape
    changed=np.any(original!=clean,axis=2)
    red=(original[:,:,0]>180)&(original[:,:,1]<100)&(original[:,:,2]<100)
    ratio=float(np.mean(red[changed])) if changed.any() else None
    assert not changed.any() or ratio>.98, (page,'UNEXPLAINED_SOURCE_DIFFERENCE',ratio)
    return dict(page=page,url=url,official_revision=REVISION,clean_file=str(dest),clean_sha256=sha(dest),
        historical_file=row['source'],historical_sha256=row['source_sha256'],same_bytes=sha(dest)==row['source_sha256'],
        same_pixels=not bool(changed.any()),changed_pixels=int(changed.sum()),
        changed_pixels_red_in_historical_fraction=ratio,network_failures=attempts)


def normalize_grouping(row):
    """Merge only a non-separable source cluster, preserving all original descriptions.

    This expresses container/child evidence inside one local DSL task rather than
    demanding overlapping peer ownership. It never reads generated outputs.
    """
    original=read(row['grouping']);groups=[dict(item,source_members=[i]) for i,item in enumerate(original)]
    changes=[]
    while True:
        native=groups_native(groups,row['canvas'],row['canvas'])
        for g in native:g['core_box']=g['box']
        try:
            flow(native);break
        except ValueError as error:
            assert str(error).startswith('UNDECLARED_2D_OVERLAP:')
            ids=set(str(error).split(':',1)[1].split(','))
            indexes=[i for i,g in enumerate(native) if g['id'] in ids]
            assert len(indexes)>1
            members=sorted(i for j in indexes for i in groups[j]['source_members'])
            boxes=[original[i]['boundingBox'] for i in members]
            box=dict(x1=min(b['x1'] for b in boxes),y1=min(b['y1'] for b in boxes),
                x2=max(b['x2'] for b in boxes),y2=max(b['y2'] for b in boxes))
            name=' / '.join(original[i]['name'] for i in members)
            description='Source regions form one overlapping or nested ownership cluster. Preserve their meaningful internal hierarchy in the local DSL. '+ ' '.join(original[i]['name']+': '+original[i].get('explanation','') for i in members)
            merged=dict(name=name,explanation=description,boundingBox=box,source_members=members)
            replacement=[]
            for i,g in enumerate(groups):
                if i==min(indexes):replacement.append(merged)
                elif i not in indexes:replacement.append(g)
            changes.append(dict(source_members=members,reason=str(error),merged_box=box))
            groups=replacement
    path=OUT/'normalized-groups'/f"{row['page']}.json";save(path,groups)
    return dict(original=row['grouping'],original_sha256=row['grouping_sha256'],normalized=str(path),
        normalized_sha256=sha(path),original_count=len(original),normalized_count=len(groups),changes=changes,
        source_members_preserved=sorted(i for g in groups for i in g['source_members'])==list(range(len(original))))


def main():
    OUT.mkdir(exist_ok=True)
    for name in ['clean-sources','normalized-groups']:(OUT/name).mkdir(exist_ok=True)
    prior=read(OLD/'COHORT.json')
    with ThreadPoolExecutor(max_workers=4) as pool:recovered=list(pool.map(recover,prior['selected']))
    groups=[normalize_grouping(r) for r in prior['selected']]
    assert all(g['source_members_preserved'] for g in groups)
    cohort=deepcopy(prior)
    for row,rec,g in zip(cohort['selected'],recovered,groups,strict=True):
        row.update(historical_source=row['source'],historical_source_sha256=row['source_sha256'],
            source=rec['clean_file'],source_sha256=rec['clean_sha256'],original_grouping=g['original'],
            original_grouping_sha256=g['original_sha256'],grouping=g['normalized'],grouping_sha256=g['normalized_sha256'])
    cohort.update(prior_source_audit=str(OLD/'SOURCE_PREPARATION.json'),official_revision=REVISION,
        source_policy='Same50 IDs and original dimensions; public pinned source PNGs replace historical OCR-overlay contamination identically for all arms. Historical files unchanged.',
        grouping_policy='Source-only normalization of non-separable overlapping/container-child regions; all original names/descriptions retained. Grouping is supplied only to the full structured path.',
        grouped_input_change='versioned_source_contract_candidate_not_yet_quality_validated',status='frozen_source_recovery_before_paid_calls')
    file=OUT/'COHORT.json'
    if file.exists():assert read(file)==cohort
    else:save(file,cohort)
    save(OUT/'SOURCE_RECOVERY_AUDIT.json',dict(status='passed',images=recovered,group_normalizations=groups,
        modified_source_ids=[r['page'] for r in recovered if not r['same_pixels']],
        grouping_changed_ids=[r['page'] for r,g in zip(prior['selected'],groups) if g['changes']],
        all_dataset_ids_preserved=True,source_html_consumed=False,all_arms_share_clean_source=True,new_api_calls=0))
    source_prepare.OUT=OUT
    source_prepare.prepare()
    print('CLEAN_SOURCE_RECOVERY_DONE',flush=True)


if __name__=='__main__':main()
