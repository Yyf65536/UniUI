"""Whole-page Direct, raw DSL and complete UniUI probe on the fixed ten sources."""
import argparse
import base64
from concurrent.futures import ThreadPoolExecutor, as_completed
from copy import deepcopy
import fcntl
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import subprocess
from threading import BoundedSemaphore

from PIL import Image

from paper_pipeline_v1.clients import LegacyClient, OfficialClient, ScopedClient, verify_release
from paper_pipeline_v1.policy import LOCAL_BATCH, MAX_OUTPUT_TOKENS
from paper_pipeline_v1.stage import stage
from paper_source_rectangles_v1 import for_group, observe
from uniui.fullpage_metrics import fullframe_ssim, load_srgb
from viewport_v3.errors import parse_json
from viewport_v3_live.client import StopRun, TerminalBatch
from viewport_v4.common import ROOT, read, save, sha
from viewport_v4.live import ocr_evidence
from viewport_v8.probe import system_proxy

from .compact_ten import evidence_table, pixel_box
from .feedback import HtmlEmitter

MODELS = ('gpt-5.6-luna','glm-5.3-flash')
ARMS = ('direct_evidence','raw')
SOURCE = ROOT/'outputs/html-paper-v1-compact-10-dev-20261109'


def prepare(output):
    previous=read(SOURCE/'PROTOCOL.json')
    verify_release(previous['release_manifest'],previous['release_sha256'])
    snapshot=Path(read(SOURCE/'CANCEL_NEW_REQUESTS.json')['previous_runner_snapshot'])
    for filename,digest in previous['input_bindings'].items():
        f=Path(filename)
        assert sha(snapshot if f.name=='compact_ten.py' else f)==digest
    sources=read(SOURCE/'SOURCES.json')
    output.mkdir(exist_ok=False)
    bindings={str(f):sha(f) for f in (Path(__file__).resolve(),SOURCE/'SOURCES.json',
            Path(__file__).with_name('feedback.py'),Path(__file__).with_name('compiler.py'),
            ROOT/'renderers/html-layout-render.js')}
    cohort={}
    for page,item in sources.items():
        entry=item['entry']
        ref=Path(entry['receipt']['reference'])
        shallow=Path(item['shallow'] or SOURCE/'shared-shallow'/f'page-{page}'/'SHALLOW.json')
        groups=entry['preflight']['groups']
        value=read(shallow)
        assert {g['id'] for g in value['groups']}=={g['id'] for g in groups}
        inputs=output/'inputs'/page
        inputs.mkdir(parents=True)
        crops,tables={},{}
        with Image.open(ref) as image:
            rectangles=observe(image)
            for group in groups:
                gid=group['id']
                crop=inputs/f'{gid}.png'
                image.crop(pixel_box(group['box'])).save(crop)
                crops[gid]=str(crop)
                tables[gid]=evidence_table(image,for_group(rectangles,group),group)
                bindings[str(crop)]=sha(crop)
        evidence=inputs/'TRACKS.json'
        save(evidence,tables)
        for f in (ref,shallow,evidence,Path(item['source_advances']),Path(entry['review']['ocr_path'])):
            bindings[str(f)]=sha(f)
        cohort[page]=dict(shallow=str(shallow),evidence=str(evidence),crops=crops,
                          local_batches=(len(groups)+LOCAL_BATCH-1)//LOCAL_BATCH)
    save(output/'PROTOCOL.json',dict(status='authorized_prepared',
      authorization_reference='User requested overall method gains on the fixed 10 screenshots instead of a prompt-only ablation.',
      pages=list(cohort),models=MODELS,arms=ARMS,cases=cohort,input_bindings=bindings,
      release_manifest=previous['release_manifest'],release_sha256=previous['release_sha256'],
      max_first_calls_per_model=len(cohort)+sum(c['local_batches'] for c in cohort.values()),
      local_structural_corrections=1,direct_corrections=0,
      asset_policy='Self-contained static output, no external assets or source screenshot embedding.'),
    )


class PromptClient:
    def __init__(self,client,semaphore,tables=None):
        self.client,self.semaphore,self.tables=client,semaphore,tables

    def call(self,tag,body,images):
        if self.tables is not None:
            gids={image['label'].split()[0] for image in images}
            tracks={k:v for k,v in self.tables.items() if k in gids}
            body['input'][0]['content'].append(dict(type='input_text',text=
                'Source track table in absolute viewport pixels. Keep the validated ownership frames. '
                'Use confident surfaces and measured edges for container sizes, gaps and background fills. '
                'For repeated rows assign a shared skeleton and preserve each row’s source positions. '
                'For separate text columns budget the widest source label and preserve spanning headings. '
                'The table is evidence. Return only the prescribed groups field.\n'+
                json.dumps(tracks,ensure_ascii=False,separators=(',',':'))))
        with self.semaphore:
            return self.client.call(tag,body,images)


def direct_body(model,entry,case):
    ref=Path(entry['receipt']['reference'])
    groups=entry['preflight']['groups']
    width,height=entry['preflight']['canvas']
    evidence=dict(viewport=[width,height],groups=groups,ocr=ocr_evidence(entry),
                  source_tracks=read(case['evidence']))
    prompt=(
      'Generate one complete standalone static HTML document, with CSS, to reconstruct the source screenshot. '
      'Use the source image and the same group crops, text and track evidence. The screenshot is the goal. '
      'Keep visible text, readable contrast, alignment, spacing and nested semantic structure. '
      'Allowed: HTML with local inline or embedded CSS, basic shapes and native static controls. '
      'Use a neutral CSS placeholder for unavailable artwork. No JS, iframes, SVG, external or embedded assets, '
      'network URLs, images, web fonts, app submission or navigation. Do not embed the source image. '
      'Set a predictable viewport and remove browser default margins. Return one JSON object with the html field.\n'
      +json.dumps(evidence,ensure_ascii=False,separators=(',',':')))
    content=[{'type':'input_text','text':prompt}]
    bindings=[]
    images=[('source viewport',ref)]+[(g['id']+' canonical crop',Path(case['crops'][g['id']])) for g in groups]
    for label,f in images:
        bindings.append(dict(label=label,path=str(f),sha256=sha(f)))
        content.extend([dict(type='input_text',text=label),dict(type='input_image',detail='high',
                        image_url='data:image/png;base64,'+base64.b64encode(f.read_bytes()).decode())])
    schema={'type':'object','additionalProperties':False,'required':['html'],
            'properties':{'html':{'type':'string','minLength':1}}}
    return dict(model=model,input=[dict(role='user',content=content)],reasoning={'effort':'low'},
                max_output_tokens=MAX_OUTPUT_TOKENS,store=False,
                text={'format':{'type':'json_schema','name':'uniui_direct_html','strict':True,'schema':schema}}),bindings


class StaticReview(HTMLParser):
    forbidden={'script','iframe','frame','frameset','img','image','picture','source','link','base','object','embed',
               'audio','video','svg','math','portal','applet'}
    url_attributes={'src','srcset','href','action','formaction','poster','data','srcdoc','background','ping'}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.issues=[]
        self.document=False

    def handle_starttag(self,tag,attrs):
        if tag=='html': self.document=True
        if tag in self.forbidden:
            self.issues.append('forbidden element '+tag)
        for name,value in attrs:
            if (name.startswith('on') or name in self.url_attributes and value and value!='#' or
                    tag=='meta' and name=='http-equiv'):
                self.issues.append('forbidden attribute '+name)


def safe_static(html):
    review=StaticReview()
    review.feed(html)
    review.close()
    if not review.document or re.search(r'(?i)url\s*\(|@import|expression\s*\(',html):
        review.issues.append('document or CSS policy')
    if review.issues:
        raise ValueError('; '.join(review.issues[:8]))


def score(folder,entry):
    source,_=load_srgb(Path(entry['receipt']['reference']),assume_untagged_srgb=True)
    render,_=load_srgb(folder/'render/GeneratedScreen.png',assume_untagged_srgb=True)
    return fullframe_ssim(source,render)['ssim_gray_fullframe_v1']


def run(output,node):
    path=output/'PROTOCOL.json'
    protocol=read(path);digest=sha(path)
    assert protocol['status']=='authorized_prepared' and protocol['models']==list(MODELS)
    verify_release(protocol['release_manifest'],protocol['release_sha256'])
    assert all(sha(f)==h for f,h in protocol['input_bindings'].items())
    sources=read(SOURCE/'SOURCES.json')
    limits={m:BoundedSemaphore(4) for m in MODELS}
    proxy=system_proxy()
    emit=HtmlEmitter(node)
    def one(model,page,arm):
        entry=sources[page]['entry'];groups=entry['preflight']['groups']
        setup=protocol['cases'][page]
        root=output/model/arm/f'page-{page}'
        root.mkdir(parents=True,exist_ok=False)
        direct=arm=='direct_evidence'
        with (root/'process.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            cap=2 if direct else 2*setup['local_batches']+2
            raw=OfficialClient(root,model,cap,proxy) if model==MODELS[0] else LegacyClient(root,model,cap)
            client=ScopedClient(raw,lock,path,digest,protocol,model,'full')
            result={'status':'not_run'}
            try:
                send=PromptClient(client,limits[model],None if direct else read(setup['evidence']))
                if direct:
                    body,bindings=direct_body(model,entry,setup)
                    text,_=send.call(f'p{page}-html-control-v1',body,bindings)
                    (root/'response.txt').write_text(text,encoding='utf-8')
                    data,errors=parse_json(text,'direct_html')
                    if errors or not isinstance(data,dict) or set(data)!={'html'} or not isinstance(data['html'],str):
                        raise ValueError('DIRECT_HTML_ENVELOPE')
                    safe_static(data['html'])
                    file=root/'index.html'
                    file.write_text(data['html'],encoding='utf-8')
                    subprocess.run([node,str(ROOT/'renderers/html-layout-render.js'),str(file),str(root/'render'),
                                    *map(str,entry['preflight']['canvas'])],check=True,timeout=90)
                    result=dict(status='rendered',ssim=score(root,entry),folder=str(root))
                else:
                    shallow=read(setup['shallow'])
                    local=[]
                    history=[]
                    for i,start in enumerate(range(0,len(groups),LOCAL_BATCH),1):
                        chunk=groups[start:start+LOCAL_BATCH]
                        ids={g['id'] for g in chunk}
                        sub=dict(shallow,groups=[g for g in shallow['groups'] if g['id'] in ids])
                        images=[('source viewport',Path(entry['receipt']['reference']))]+[
                            (g['id']+' canonical crop',Path(setup['crops'][g['id']])) for g in chunk]
                        val,meta=stage(send,root,page,'local',i,entry,chunk,images,sub,model=model,
                                       source_advances=read(sources[page]['source_advances']))
                        local.extend(val['locals'])
                        history.append(meta['attempt'])
                    rendered=emit(root/'rendered',shallow,{'locals':local},entry)
                    result=dict(status='rendered',ssim=score(rendered,entry),folder=str(rendered),
                                geometry_issues=len(read(rendered/'STRONG_GATE.json')['issues']),attempts=history)
            except (StopRun,TerminalBatch) as e:
                result=dict(status='generation_failed',reason=str(e))
            except (AssertionError,ValueError,KeyError,subprocess.SubprocessError) as e:
                result=dict(status='invalid_or_render_failed',reason=str(e))
            finally:
                save(root/'RESULT.json',result)
                print(model,page,arm,result['status'],result.get('reason',''),flush=True)
                client.close()
    with ThreadPoolExecutor(max_workers=20) as pool:
        pending=[pool.submit(one,model,page,arm) for page in protocol['pages'] for model in MODELS for arm in ARMS]
        for task in as_completed(pending):
            task.result()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    parser.add_argument('node')
    args=parser.parse_args()
    output=args.output.resolve()
    prepare(output)
    run(output,args.node)


if __name__=='__main__':
    main()
