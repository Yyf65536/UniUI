"""Bounded official GPT probe of the four previously unsupported source layouts."""
import fcntl,math,os,json,traceback,unicodedata,re
from copy import deepcopy
from PIL import Image
from .common import *
from .compiler import compose,compile_rn
from .contracts import check_local
from .gates import gate
from viewport_v3.contracts import check_shallow
from viewport_v3.errors import parse_json,ContractError
from viewport_v3_live import run as base
from viewport_v3_live.wire import lower_shallow,lower_local
from viewport_v3_live.transport_recovery import Client
from viewport_v3_live.client import StopRun,TerminalBatch
from viewport_v3_live.geometry_gate import inventory
from viewport_v2.regions import area
LIVE=OUT/'openai-1';PAGES=['159','129','2','177']

def ocr_evidence(entry):
    texts=read(entry['review']['ocr_path'])['texts'];groups=entry['preflight']['groups'];sx=entry['receipt']['transform']['scale_xy'][0];sy=entry['receipt']['transform']['scale_xy'][1]
    result={g['id']:[] for g in groups}
    for t in texts:
        b=[t['column_min'],t['row_min'],t['column_max'],t['row_max']]
        # Prefer source cores, not an expanded ownership box from an unrelated row.
        ranked=sorted([(area(b,g['native_core_box']),g['id']) for g in groups],reverse=True)
        if ranked[0][0]<=0:continue
        result[ranked[0][1]].append({'text':t['content'],'source_ocr_id':t['id'],
            'canonical_box':[b[0]*sx,b[1]*sy,b[2]*sx,b[3]*sy],
            'note':'OCR evidence; image authoritative for recognition, do not omit supported visible content'})
    return result

def request(stage,entry,chunk,images,shallow=None,background=None,repair=None):
    evidence=ocr_evidence(entry);canvas=entry['preflight']['canvas']
    clean=[]
    for g in chunk:
        b=g['box'];clean.append({k:g[k] for k in ['id','name','description','box','core_box']})
        clean[-1].update(available_width=b[2]-b[0],available_height=b[3]-b[1],source_ocr=evidence[g['id']],
                       suggested_node_budget=240//len(entry['preflight']['groups']))
    body,bindings=base.body(stage,clean,canvas,images,shallow,background,repair)
    constraints='''V4 source topology is fixed by the host. All image crops and coordinates are CANONICAL pixels, never native pixels. Local root fits available_width/available_height. Start content at its core_box offset within box, using ordinary nested flex and padding. Sum child heights + all gaps/padding/borders before emitting. Do not rely on flexShrink to shrink Text glyphs. Never put a fixed height on Text to conceal wrapping. Preserve source typography: estimate fontSize/lineHeight from canonical crop and OCR heights, not generic mobile defaults. Do not shrink text or omit labels to obtain a pass. Every text range and node must stay inside its ownership box. Render visible labels and application controls; unsupported photos/logo artwork are an explicit limitation, never replaced with invented labels. Blank editor regions must be actual editable TextInput, not empty containers. For a source non_occluding overlay group, use no opaque background fills and keep actual text separated from the other group's text. For source occluding toolbar, preserve underlying content as well as toolbar. This is source reconstruction, not a list of OCR lines: preserve row/column hierarchy and source relative placement.'''
    body['input'][0]['content'].append({'type':'input_text','text':constraints+'\nSOURCE_TOPOLOGY_RELATIONS='+json.dumps(entry['preflight']['topology']['layers'],ensure_ascii=False)})
    return body,bindings

def call(client,page,stage,index,entry,chunk,images,shallow=None,background=None):
    folder=LIVE/f'page-{page}'/f'{stage}-{index:02d}';folder.mkdir(parents=True,exist_ok=True)
    if (folder/'ACCEPTED.json').exists():return read(folder/'ACCEPTED.json')['canonical']
    repair=None
    for attempt in [1,2]:
        tag=f'p{page}-{stage}{index}-v{attempt}';body,bindings=request(stage,entry,chunk,images,shallow,background,repair)
        prior=[e for e in client.events() if e['stage']==tag and e['event']=='completed']
        if prior:
            raw=read(prior[-1]['response_file']);assert raw['status']=='completed'
            text=''.join(c['text'] for o in raw['output'] for c in o.get('content',[]) if c['type']=='output_text')
        else:text,raw=client.call(tag,body,bindings)
        p=folder/f'v{attempt}.txt'
        if not p.exists():p.write_text(text)
        value,errors=parse_json(text,stage)
        try:
            if errors:raise ContractError(errors)
            if stage=='shallow':canonical=base.check(check_shallow(lower_shallow(value,chunk,background),chunk))
            else:canonical=base.check(check_local(lower_local(value,chunk,shallow)[0],shallow,chunk))
            save(folder/'ACCEPTED.json',{'canonical':canonical,'attempt':attempt,'wire_sha256':sha(p),'group_ids':[g['id'] for g in chunk]})
            print(tag,'accepted',flush=True);return canonical
        except ContractError as exc:
            save(folder/f'v{attempt}.rejected.json',{'issues':exc.issues})
            repair={'previous_output':value,'errors':exc.issues}
    raise TerminalBatch('STRUCTURAL_CORRECTION_EXHAUSTED:'+tag)

def emit_render(folder,shallow,local,pre):
    u=compose(shallow,local,pre);code,proof=compile_rn(u)
    save(folder/'shallow.json',shallow);save(folder/'local.json',local);save(folder/'unified-dsl.json',u);save(folder/'COMPILE_PROOF.json',proof)
    (folder/'GeneratedScreen.tsx').write_text(code);render(folder,u)
    result=gate(u,read(folder/'render/GeneratedScreen.json'));save(folder/'STRONG_GATE.json',result)
    return result

def content_audit(local,entry):
    def normalize(s):return ''.join(c for c in unicodedata.normalize('NFKC',s) if c.isalnum()).lower()
    def texts(n):return ''.join(str(n.get(k,'')) for k in ['text','placeholder','value'])+''.join(texts(c) for c in n.get('children',[]))
    evidence=ocr_evidence(entry);rows=[]
    for item in local['locals']:
        content=normalize(texts(item['root']))
        for e in evidence[item['group_id']]:
            s=normalize(e['text']);rows.append(dict(group=item['group_id'],text=e['text'],source_ocr_id=e['source_ocr_id'],exact_normalized_substring=(s in content)))
    return {'rows':rows,'unmatched':[r for r in rows if not r['exact_normalized_substring']],
            'meaning':'automatic OCR cross-check only; recognition errors and split/reordered text need source review, not blanket dismissal',
            'source_artwork_not_expressible_in_current_8_kinds':True}

def synthesize(client,page,entry):
    folder=LIVE/f'page-{page}';folder.mkdir(exist_ok=True);pre=entry['preflight'];groups=pre['groups'];canvas=pre['canvas']
    overview=[('canonical application viewport',Path(entry['receipt']['reference']))];shrows=[];background=None
    for i,chunk in enumerate(base.batches(groups,12),1):
        result=call(client,page,'shallow',i,entry,chunk,overview,background=background);background=result['background'];shrows+=result['groups']
    sh=base.check(check_shallow({'schema':'uniui-shallow-v2','background':background,'groups':shrows},groups));save(folder/'shallow.json',sh)
    locals_=[]
    with Image.open(entry['receipt']['reference']) as im:
        for i,chunk in enumerate(base.batches(groups,3),1):
            images=list(overview)
            for g in chunk:
                b=g['box'];p=folder/'crops'/f'{g["id"]}.png';p.parent.mkdir(exist_ok=True)
                if not p.exists():im.crop([math.floor(b[0]),math.floor(b[1]),math.ceil(b[2]),math.ceil(b[3])]).save(p)
                images.append((g['id']+' CANONICAL crop; available box '+str(b),p))
            ids={g['id'] for g in chunk};sub=dict(sh,groups=[g for g in sh['groups'] if g['id'] in ids])
            result=call(client,page,'local',i,entry,chunk,images,shallow=sub);locals_+=result['locals']
    local=base.check(check_local({'locals':locals_},sh,groups));initial=folder/'initial';initial.mkdir(exist_ok=False)
    result=emit_render(initial,sh,local,pre);save(initial/'CONTENT_AUDIT.json',content_audit(local,entry))
    # At most one correction per original local batch, shared between schema and geometry.
    original=deepcopy(local);corrected=[]
    if result['issues']:
        for i,chunk in enumerate(base.batches(groups,3),1):
            ids={g['id'] for g in chunk};errors=[e for e in result['issues'] if e.get('group') in ids]
            accepted=read(folder/f'local-{i:02d}/ACCEPTED.json')
            if not errors or accepted['attempt']!=1:continue
            sub=dict(sh,groups=[g for g in sh['groups'] if g['id'] in ids]);old={x['group_id']:x['root'] for x in local['locals'] if x['group_id'] in ids}
            wire=read(folder/f'local-{i:02d}/v1.txt');geometry=read(initial/'render/GeneratedScreen.json')['diagnostics']
            repair={'previous_output':wire,'errors':errors,'measured_nodes':[x for x in geometry['dslGeometry'] if any(x['id'].startswith(g+'__') for g in ids)],
                'instruction':'Fix layout only; every text/icon/action and topology must be preserved exactly. Font sizes and line heights may not decrease. No fixed Text heights, clipping, ellipsis, content deletion, empty spacers or per-leaf positioning. Correct total spacing, widths, wrapping or container arrangement against the source.'}
            images=overview+[(g['id']+' canonical crop',folder/'crops'/f'{g["id"]}.png') for g in chunk]
            body,bindings=request('local',entry,chunk,images,sub,repair=repair)
            text,raw=client.call(f'p{page}-local{i}-geometry-v2',body,bindings);dest=folder/f'local-{i:02d}'
            (dest/'geometry-v2.txt').write_text(text);value,errs=parse_json(text,'local')
            try:
                if errs:raise ContractError(errs)
                value=base.check(check_local(lower_local(value,chunk,sub)[0],sub,chunk))
                def fonts(n):
                    vals=[]
                    if n['kind'] in ('text','input'):vals.append((n['kind'],n.get('text'),n.get('placeholder'),n.get('value'),n['style']['fontSize'],n['style']['lineHeight']))
                    for c in n.get('children',[]):vals+=fonts(c)
                    return sorted(vals,key=str)
                for x in value['locals']:
                    before=old[x['group_id']];after=x['root']
                    if inventory(before)!=inventory(after):raise ValueError('CONTENT_CHANGED')
                    bf,af=fonts(before),fonts(after)
                    if len(bf)!=len(af) or any(a[:4]!=b[:4] or a[4]<b[4] or a[5]<b[5] for a,b in zip(af,bf)):raise ValueError('TYPOGRAPHY_REDUCED_OR_TEXT_CHANGED')
                replacements={x['group_id']:x for x in value['locals']};local['locals']=[replacements.get(x['group_id'],x) for x in local['locals']]
                corrected.extend(ids);save(dest/'GEOMETRY_CORRECTION.json',{'accepted':True,'content_preserved':True,'typography_not_reduced':True})
            except (ValueError,ContractError) as exc:save(dest/'GEOMETRY_CORRECTION.json',{'accepted':False,'reason':str(exc)})
    final=initial
    if corrected:
        final=folder/'corrected';final.mkdir(exist_ok=False);result=emit_render(final,sh,local,pre);save(final/'CONTENT_AUDIT.json',content_audit(local,entry))
    return {'page':page,'status':'geometry_passed' if result['geometry_check_passed'] else 'geometry_failed',
            'final_folder':str(final),'issues':result['issues'],'source_content_review_pending':bool(read(final/'CONTENT_AUDIT.json')['unmatched'])}

def init():
    fixtures=read(OUT/'topology-fixtures-1/SUMMARY.json');assert all(r['passed'] for r in fixtures['rows'])
    LIVE.mkdir(exist_ok=False);bindings={str(p):sha(p) for p in Path(__file__).parent.glob('*.py')}
    bindings[str(OUT/'SOURCES.json')]=sha(OUT/'SOURCES.json')
    save(LIVE/'PROTOCOL.json',{'pages':PAGES,'model':'gpt-5.6-terra','reasoning':'low','max_physical_requests':48,
         'shared_corrections_per_batch':1,'implementation_bindings':bindings,'source_binding':sha(OUT/'SOURCES.json'),
         'prior_phase_requests':29,'current_phase_requests':0,'original_scores_readonly':True})
    save(LIVE/'PROGRESS.json',{'status':'prepared','pid':None,'pages':{}})

def run():
    with (LIVE/'process.lock').open('a') as f:
        fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        progress=read(LIVE/'PROGRESS.json');assert progress['status']=='prepared'
        for p,d in read(LIVE/'PROTOCOL.json')['implementation_bindings'].items():assert sha(p)==d,p
        verify();sources=read(OUT/'SOURCES.json');client=Client(LIVE,cap=48)
        progress.update(status='running',pid=os.getpid());save(LIVE/'PROGRESS.json',progress)
        try:
            for p in PAGES:
                progress['current_page']=p;save(LIVE/'PROGRESS.json',progress)
                try:row=synthesize(client,p,sources[p])
                except TerminalBatch as exc:row={'page':p,'status':'generation_failed','error':str(exc)}
                progress['pages'][p]=row;save(LIVE/f'page-{p}/RESULT.json',row);save(LIVE/'PROGRESS.json',progress)
                print(p,row['status'],flush=True)
            save(LIVE/'PRESERVATION.json',verify());progress['status']='completed'
        except Exception as exc:
            progress.update(status='stopped',error=type(exc).__name__+':'+str(exc));save(LIVE/'LOCAL_STOP.json',{'error':progress['error'],'traceback':traceback.format_exc()});raise
        finally:client.close();progress['pid']=None;save(LIVE/'PROGRESS.json',progress)
if __name__=='__main__':
 import sys
 {'init':init,'run':run}[sys.argv[1]]()
