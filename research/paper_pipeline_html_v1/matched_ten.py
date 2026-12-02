"""Equal scheduled budget, identical saved source evidence, direct HTML vs UniUI."""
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

from paper_backdrop_planes_v1 import html_planes, planes, release_group_paint
from paper_canvas_surface_v1 import html_underlay, reveal, surface, surround_color
from paper_pipeline_v1.clients import LegacyClient, OfficialClient, ScopedClient, verify_release
from paper_pipeline_v1.policy import MAX_OUTPUT_TOKENS
from uniui.fullpage_metrics import load_srgb
from viewport_v3.errors import parse_json
from viewport_v3_live.client import StopRun, TerminalBatch
from viewport_v4.common import ROOT, read, save, sha
from viewport_v8.probe import system_proxy

from .compiler import compile_html, css
from .landmarks import SECTION, lower_landmarks
from .overall_ten import SOURCE, StaticReview, score

PREVIOUS=ROOT/'outputs/html-paper-v1-overall-10-dev-20261109'
TOKEN_LIMIT=MAX_OUTPUT_TOKENS


def extract(prompt, marker):
    blocks=[p.split(marker,1)[1] for p in prompt if marker in p]
    if len(blocks)!=1:
        raise ValueError('MISSING_SOURCE_EVIDENCE:'+marker)
    return json.JSONDecoder().raw_decode(blocks[0])[0]


def prepare(output):
    prior=read(PREVIOUS/'PROTOCOL.json')
    verify_release(prior['release_manifest'],prior['release_sha256'])
    assert all(sha(p)==h for p,h in prior['input_bindings'].items())
    inputs=read(SOURCE/'SOURCES.json')
    output.mkdir(exist_ok=False)
    bindings={}
    cases={}
    for page in prior['pages']:
        entry=inputs[page]['entry']; source=Path(entry['receipt']['reference'])
        image,_=load_srgb(source,assume_untagged_srgb=True)
        groups=entry['preflight']['groups']
        backdrop=surface(image,groups)
        record=dict(closed=backdrop,planes=[] if backdrop else planes(image,groups),
                    surround=surround_color(image) if backdrop else None)
        directory=output/'inputs'/page;directory.mkdir(parents=True)
        paint=directory/'BACKDROP.json';save(paint,record)
        bindings[str(paint)]=sha(paint)
        bindings[str(source)]=sha(source)
        shallow=Path(prior['cases'][page]['shallow']);bindings[str(shallow)]=sha(shallow)
        cases[page]=dict(shallow=str(shallow),paint=str(paint),models={})
        for model in prior['models']:
            root=PREVIOUS/model/'raw'/f'page-{page}'
            reqs=[]
            for line in (root/'requests.jsonl').read_text().splitlines():
                event=json.loads(line)
                if event['event']!='started' or not re.fullmatch(r'p.+-local\d+-v1',event['stage']):
                    continue
                path=Path(event['request_file'])
                if path in reqs:continue
                req=read(path)
                reqs.append(path)
                assert req['model']==model and req['max_output_tokens']==TOKEN_LIMIT
                for item in req['images']:
                    assert sha(item['path'])==item['sha256']
                    bindings[item['path']]=item['sha256']
                bindings[str(path)]=sha(path)
            expected=prior['cases'][page]['local_batches']
            assert len(reqs)==expected
            case=dict(requests=list(map(str,reqs)),physical_cap=2*expected,
                      max_output_tokens=2*expected*TOKEN_LIMIT)
            cases[page]['models'][model]=case
            for arm in ('raw','full'):
                status=PREVIOUS/model/arm/f'page-{page}'/'RESULT.json'
                bindings[str(status)]=sha(status)
                data=read(status)
                if data['status']=='rendered':
                    for f in ('local.json','shallow.json','STRONG_GATE.json','render/GeneratedScreen.json'):
                        path=Path(data['folder'])/f
                        bindings[str(path)]=sha(path)
    for f in (Path(__file__).resolve(),SOURCE/'SOURCES.json',PREVIOUS/'PROTOCOL.json',
              ROOT/'research/paper_backdrop_planes_v1.py',ROOT/'research/paper_canvas_surface_v1.py',
              ROOT/'renderers/html-layout-render.js',Path(__file__).with_name('compiler.py')):
        bindings[str(f)]=sha(f)
    save(output/'PROTOCOL.json',dict(status='authorized_prepared',
        authorization_reference='User requested an overall comparison with matched perception and budget on the same ten sources.',
        pages=prior['pages'],models=prior['models'],cases=cases,arms=['direct_groups','raw','full'],
        inference_budget='Same planned group batches, image hashes, low reasoning, two physical slots per batch, 16384 output tokens per slot. Shared shallow is supplied to both arms and reported separately.',
        source_perception='Exact archived source-and-plan block, width brackets, surface tracks, overview and crops; common source-frame composition and backdrop.',
        controls='No DSL direct HTML fragments for the same owned groups; one generation plus at most one structural retry.',
        measured_budget='Reported actual input and output tokens may differ because task/schema and generated length differ.',
        input_bindings=bindings,release_manifest=prior['release_manifest'],release_sha256=prior['release_sha256']))


def build_request(archived):
    prompts=archived['prompt']
    source=extract(prompts,'SOURCE_AND_PLAN=')
    widths=extract(prompts,'SOURCE_INITIAL_WIDTH_BRACKETS=')
    track=[t for t in prompts if t.startswith('Source track table')][0]
    surfaces=json.JSONDecoder().raw_decode(track.split('\n',1)[1])[0]
    ids=[g['id'] for g in source['groups']]
    data=dict(source_and_plan=source,source_width_brackets=widths,source_tracks=surfaces)
    prompt=(
      'Reconstruct the visible interface with static HTML and inline CSS. Produce one independent fragment for each requested group. '
      'The host already positions and sizes every group at the source ownership frame. Within it, coordinates are group-local. '
      'Use the same crops, OCR, widths, source tracks and evidence below. Preserve all visible text, controls, hierarchy and geometry. '
      'Use semantic HTML and CSS layouts, including positioned elements if useful. CSS shapes can stand in for unavailable artwork. '
      'Keep each fragment inside its frame and use an explicit background field for a solid fill spanning the entire group. '
      'Use null for that field when the group should remain transparent. Use narrower surface fills inside the fragment where visible. '
      'Return only JSON with groups, each key exactly as requested and each value containing only html and background. '
      'Each html string is a fragment with inline style only. No document wrapper, script, external URLs, images, SVG, iframe, '
      'embedded assets or copying source pixels.\nSOURCE_EVIDENCE='
      +json.dumps(data,ensure_ascii=False,separators=(',',':')))
    content=[dict(type='input_text',text=prompt)]
    bindings=archived['images']
    for item in bindings:
        path=Path(item['path'])
        assert sha(path)==item['sha256']
        content.extend([dict(type='input_text',text=item['label']),dict(type='input_image',detail='high',
          image_url='data:image/png;base64,'+base64.b64encode(path.read_bytes()).decode())])
    item={'type':'object','additionalProperties':False,'required':['html','background'],'properties':{
       'html':{'type':'string','minLength':1},
       'background':{'anyOf':[{'type':'string','pattern':'^#[0-9a-fA-F]{6}$'},{'type':'null'}]}}}
    schema={'type':'object','additionalProperties':False,'required':['groups'],'properties':{
        'groups':{'type':'object','additionalProperties':False,'required':ids,
                  'properties':{i:item for i in ids}}}}
    return dict(model=archived['model'],input=[dict(role='user',content=content)],reasoning={'effort':'low'},
        max_output_tokens=TOKEN_LIMIT,store=False,
        text={'format':{'type':'json_schema','name':'direct_html_groups','strict':True,'schema':schema}}),bindings,ids


class FragmentReview(StaticReview):
    forbidden=StaticReview.forbidden|{'html','head','body','main','style','meta','template','noscript'}
    allowed={'div','span','p','h1','h2','h3','h4','h5','h6','article','header','footer','aside','nav',
             'strong','b','i','em','small','sub','sup','code','pre','blockquote','br','hr',
             'section','ol','ul','li','dl','dt','dd','table','thead','tbody','tfoot','tr','th','td',
             'button','input','label','textarea','select','option','a','figure','figcaption','details','summary'}
    void={'br','hr','input'}

    def __init__(self):
        super().__init__()
        self.stack=[]

    def handle_starttag(self,tag,attrs):
        super().handle_starttag(tag,attrs)
        if tag not in self.allowed:self.issues.append('unknown element '+tag)
        if tag not in self.void:self.stack.append(tag)
        if any(k=='style' and v and re.search(r'(?i)url\s*\(|@import|expression\s*\(|position\s*:\s*fixed',v)
               for k,v in attrs):
            self.issues.append('unsupported CSS')

    def handle_endtag(self,tag):
        if tag in self.void:
            return
        if not self.stack or self.stack[-1]!=tag:
            self.issues.append('unbalanced element '+tag)
        else:
            self.stack.pop()

    def handle_startendtag(self,tag,attrs):
        self.handle_starttag(tag,attrs)
        self.handle_endtag(tag)


def validate(text,ids):
    obj,issues=parse_json(text,'direct_html_groups')
    if issues or not isinstance(obj,dict) or set(obj)!={'groups'} or not isinstance(obj['groups'],dict):
        return None,'JSON groups envelope'
    groups=obj['groups']
    if set(groups)!=set(ids):
        return None,'expected group IDs '+str(ids)
    for gid,item in groups.items():
        if (not isinstance(item,dict) or set(item)!={'html','background'} or
            not isinstance(item['html'],str) or not item['html'].strip() or
            item['background'] is not None and (not isinstance(item['background'],str)
                or not re.fullmatch(r'#[0-9a-fA-F]{6}',item['background']))):
            return None,'invalid fragment fields in '+gid
        p=FragmentReview()
        p.feed(item['html']);p.close()
        if p.issues or p.stack:
            return None,gid+' '+', '.join((p.issues+['unclosed '+x for x in p.stack])[:8])
    return groups,None


def direct_fragment(client, root, page, index, file, semaphore):
    body,bindings,ids=build_request(read(file))
    for attempt in (1,2):
        with semaphore:
            text,_=client.call(f'p{page}-html-batch{index}-v{attempt}',body,bindings)
        (root/f'batch-{index}-v{attempt}.txt').write_text(text,encoding='utf-8')
        value,error=validate(text,ids)
        save(root/f'batch-{index}-v{attempt}.VALIDATION.json',dict(valid=not error,error=error))
        if value is not None:
            return value,attempt
        body['input'][0]['content'].append(dict(type='input_text',text=
            'One validity correction. Preserve the interface. Fix only this validation error: '+error+
            '\nYour previous response:\n'+text))
    raise ValueError('DIRECT_FRAGMENT_CORRECTION_EXHAUSTED:'+str(index)+':'+error)


def common_paint(shallow,local,entry,record,image):
    if record['closed'] and record['surround'] and 'gradient' not in shallow['background']:
        shallow=deepcopy(shallow);shallow['background']['color']=record['surround']
        local,changes=reveal(local,entry['preflight']['groups'],image,record['closed'],record['surround'])
    else:
        local,changes=release_group_paint(local,entry['preflight']['groups'],record['planes'])
    return shallow,local,changes


def paint_html(html,record):
    return (html_underlay(html,record['closed'],css) if record['closed'] else
            html_planes(html,record['planes'],css))


def direct_compose(shallow, groups,entry,record,image):
    # Use the same source frame and ordered topology without reading any generated local DSL.
    plan={g['id']:g for g in shallow['groups']}
    local={'locals':[]}
    for g in entry['preflight']['groups']:
        gid=g['id'];b=g['box']
        style=dict(width=b[2]-b[0],height=b[3]-b[1])
        if groups[gid]['background']:
            style['backgroundColor']=groups[gid]['background']
        local['locals'].append(dict(group_id=gid,root=dict(
            kind=plan[gid]['layout'],id=gid+'__host',role='owned group frame',style=style,
            children=[dict(id=gid+'__placeholder',kind='text',role='host slot',text='slot',
                           style=dict(fontSize=1,lineHeight=1,color='#000000'))])))
    shallow,local,changes=common_paint(shallow,local,entry,record,image)
    fills={i['group_id']:i['root']['style'].get('backgroundColor') for i in local['locals']}
    page,_,dsl=compile_html(shallow,local,entry['preflight'])
    seen=set()
    def fill(m):
        gid=m['id'];seen.add(gid)
        style=';position:relative'+(';background-color:'+fills[gid] if fills[gid] else '')
        attrs=m['attributes']
        assert attrs.endswith('"')
        return f'<section{attrs[:-1]}{style}">{groups[gid]["html"]}</section>'
    page=SECTION.sub(fill,page)
    assert seen==groups.keys()
    return paint_html(page,record),changes


def render(root,html,entry,node):
    file=root/'index.html'
    file.write_text(html,encoding='utf-8')
    subprocess.run([node,str(ROOT/'renderers/html-layout-render.js'),str(file),str(root/'render'),
                    *map(str,entry['preflight']['canvas'])],check=True,timeout=90)
    return score(root,entry)


def existing(root,prior,entry,record,image,node,arm):
    result=read(prior/'RESULT.json')
    if result['status']!='rendered':
        return dict(status='blocked',reason=result.get('reason',result['status']))
    src=Path(result['folder'])
    sh,local=[read(src/f'{key}.json') for key in ('shallow','local')]
    sh,local,changes=common_paint(sh,local,entry,record,image)
    html,_,dsl=compile_html(sh,local,entry['preflight'])
    code=paint_html(html,record)
    if arm=='full':
        code,_=lower_landmarks(code,dsl)
    value=render(root,code,entry,node)
    previous=read(src/'render/GeneratedScreen.json')['diagnostics']
    assert read(root/'render/GeneratedScreen.json')['diagnostics']==previous
    save(root/'unified-dsl.json',dsl)
    return dict(status='rendered',ssim=value,previous_ssim=result['ssim'],folder=str(root),paint=changes,
                geometry_issues=result.get('geometry_issues'))


def run(output,node):
    path=output/'PROTOCOL.json';p=read(path);digest=sha(path)
    assert p['status']=='authorized_prepared' and all(sha(f)==h for f,h in p['input_bindings'].items())
    verify_release(p['release_manifest'],p['release_sha256'])
    sources=read(SOURCE/'SOURCES.json')
    proxy=system_proxy()
    limits={m:BoundedSemaphore(4) for m in p['models']}

    def task(model,page,arm):
        entry=sources[page]['entry'];case=p['cases'][page]
        root=output/model/arm/f'page-{page}'
        root.mkdir(parents=True,exist_ok=False)
        record=read(case['paint'])
        image,_=load_srgb(Path(entry['receipt']['reference']),assume_untagged_srgb=True)
        if arm!='direct_groups':
            prior=PREVIOUS/model/arm/f'page-{page}'
            try:result=existing(root,prior,entry,record,image,node,arm)
            except (AssertionError,ValueError,KeyError,subprocess.SubprocessError) as e:
                result=dict(status='render_failed',reason=str(e))
        else:
            result=dict(status='not_run')
            setup=case['models'][model]
            with (root/'process.lock').open('a') as lock:
                fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                cap=setup['physical_cap']
                provider=(OfficialClient(root,model,cap,proxy) if model==p['models'][0]
                          else LegacyClient(root,model,cap))
                client=ScopedClient(provider,lock,path,digest,p,model,'full')
                try:
                    all_groups={};attempts=[]
                    for i,request in enumerate(setup['requests'],1):
                        value,attempt=direct_fragment(client,root,page,i,request,limits[model])
                        all_groups.update(value);attempts.append(attempt)
                    html,changes=direct_compose(read(case['shallow']),all_groups,entry,record,image)
                    result=dict(status='rendered',ssim=render(root,html,entry,node),folder=str(root),
                                attempts=attempts,paint=changes)
                except (StopRun,TerminalBatch,AssertionError,ValueError,KeyError,subprocess.SubprocessError) as e:
                    result=dict(status='failed',reason=str(e))
                finally:
                    client.close()
        save(root/'RESULT.json',result)
        print(model,page,arm,result['status'],result.get('reason',''),flush=True)
    with ThreadPoolExecutor(max_workers=18) as pool:
        pending=[pool.submit(task,m,page,arm) for page in p['pages'] for m in p['models'] for arm in p['arms']]
        for future in as_completed(pending):future.result()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    parser.add_argument('node')
    args=parser.parse_args()
    out=args.output.resolve()
    prepare(out)
    run(out,args.node)


if __name__=='__main__':
    main()
