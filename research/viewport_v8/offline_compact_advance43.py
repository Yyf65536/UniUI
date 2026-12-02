"""Fixed20 source-reference compression audit; constructs, never sends requests."""
from pathlib import Path
from copy import deepcopy
from viewport_v4.common import ROOT,read,sha,now
from .offline_text_advance41 import OUT,OLD,PROBE,save
from .producer_v13 import request,PREFIX,expand,compact
from .producer_v12 import request as previous,PREFIX as OLD_PREFIX
from .source_advance_evidence_v2 import validated_chunk

D=OUT/'offline-compact-advance43'


def run():
    D.mkdir(exist_ok=False);sources=read(OLD/'SOURCES.json');protocol=read(OLD/'PROTOCOL.json')
    cache_dir=OUT/'offline-source-advance42';audit=read(cache_dir/'AUDIT_REPORT.json')
    assert len(audit['actual_request_transport_checks'])==40
    assert all(sha(p)==h for p,h in audit['implementation_bindings'].items())
    bindings={str(p):sha(p) for p in [Path(__file__),ROOT/'research/viewport_v8/producer_v13.py',cache_dir/'AUDIT_REPORT.json']}
    bindings.update({str(cache_dir/(p+'.json')):sha(cache_dir/(p+'.json')) for p in protocol['pages']})
    save(D/'PROTOCOL.json',{'created':now(),'pages':protocol['pages'],'models':protocol['models'],
        'scope':'all20 source caches; actual first local3-group request for each model/page; no API',
        'inputs':bindings,'new_api_calls':0,'screen_rerenders':0,'no_font_content_or_gate_changes':True})
    receipts=[];all_source_rows=0
    for page in protocol['pages']:
        entry=sources[page];cache=read(cache_dir/(page+'.json'))
        evidence=validated_chunk(entry,entry['preflight']['groups'],cache)
        # Exercise all source rows, including groups outside the first chunk.
        full_plan={'groups':[{'id':gid,'source_ocr':[{'source_ocr_id':r['source_ocr_id'],'text':r['text'],
            'local_ink_box_xyxy':r['source_box_local_xyxy'],
            'observed_ink_size_px':{'width':r['source_line_width_css_px']}} for r in rows]} for gid,rows in evidence.items()]}
        assert expand(compact(evidence,full_plan),full_plan)==evidence
        all_source_rows+=sum(len(rows) for rows in evidence.values())
        for model in protocol['models']:
            parent=OLD/model/'full'/('page-'+page);sh=read(parent/'shallow.json')
            chunk=entry['preflight']['groups'][:3];ids={g['id'] for g in chunk}
            sub=dict(sh,groups=[g for g in sh['groups'] if g['id'] in ids])
            images=[('canonical application viewport',Path(entry['receipt']['reference']))]
            images += [(g['id']+' canonical crop',parent/'crops'/(g['id']+'.png')) for g in chunk]
            args=(model,'local',entry,chunk,images,sub)
            body,ib=request(*args,source_advances=cache);old,ob=previous(*args,source_advances=cache)
            blocks=body['input'][0]['content'];oldblocks=old['input'][0]['content']
            assert len(blocks)==len(oldblocks) and ib==ob
            newblock=[b for b in blocks if b['type']=='input_text' and PREFIX in b['text']][0]
            oldblock=[b for b in oldblocks if b['type']=='input_text' and OLD_PREFIX in b['text']][0]
            normalized=deepcopy(body);normalized['input'][0]['content'][blocks.index(newblock)]=oldblock
            assert normalized==old
            oldbytes=len(oldblock['text'].encode());newbytes=len(newblock['text'].encode());assert newbytes<oldbytes
            receipts.append({'model':model,'page':page,'group_ids':[g['id'] for g in chunk],
                'v12_added_bytes':oldbytes,'v13_added_bytes':newbytes,'saved_bytes':oldbytes-newbytes,
                'lossless_roundtrip':True,'schema_images_model_budget_unchanged':True,'request_sent':False})
    assert all_source_rows==740 and len(receipts)==40
    hc={}
    for f in [OLD/'FREEZE.json',PROBE/'FREEZE.json',ROOT/'outputs/uniform-viewport20-3model-20261103/UPSTREAM_FREEZE.json']:
        h=read(f);h=h.get('bindings',h);assert all(sha(p)==v for p,v in h.items());hc[str(f)]=len(h)
    assert all(sha(p)==h for p,h in bindings.items())
    save(D/'AUDIT_REPORT.json',{'created':now(),'source_pages':20,'source_rows_exact_roundtrip':740,
        'receipts':receipts,'historical_hash_counts':hc,'new_api_calls':0,'screen_rerenders':0,
        'v12_added_bytes_total':sum(r['v12_added_bytes'] for r in receipts),
        'v13_added_bytes_total':sum(r['v13_added_bytes'] for r in receipts),
        'token_counts_not_estimated':True,'online_first_generation_effect_unverified':True})
    print({'checks':len(receipts),'source_rows':740,'v12_bytes':sum(r['v12_added_bytes'] for r in receipts),
        'v13_bytes':sum(r['v13_added_bytes'] for r in receipts)})


if __name__=='__main__':run()
