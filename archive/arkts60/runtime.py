"""Serialized native ArkUI builds/captures; raw failures retained, no paid calls."""
from common import *
import subprocess, time, re, shutil
from PIL import Image, ImageChops

class NativeFailure(RuntimeError):
    def __init__(self,stage,detail):super().__init__(stage+':'+detail);self.stage=stage

def command(args,log,timeout=90,cwd=None):
    log=Path(log);log.parent.mkdir(parents=True,exist_ok=True)
    start=time.monotonic()
    try:
        p=subprocess.run(list(map(str,args)),cwd=cwd,env=ENV,capture_output=True,text=True,timeout=timeout)
        code=p.returncode;output=p.stdout+'\n'+p.stderr
    except subprocess.TimeoutExpired as exc:code=124;output='TIMEOUT '+str(exc)
    log.write_text(repr(list(map(str,args)))+'\n'+output+'\nexit='+str(code))
    return {'returncode':code,'output':output,'seconds':time.monotonic()-start,'log':str(log)}

def hdc(args,log,timeout=45):
    out=command([HDC,'-t',read(N/'ACTIVE_DEVICE.json')['target'],*args],log,timeout)
    if out['returncode'] or '[Fail]' in out['output']:raise NativeFailure('device_command',out['output'][-1500:])
    return out

def nodes(tree):
    yield tree.get('attributes',{})
    for child in tree.get('children',[]):yield from nodes(child)

def box(attribute):
    raw=attribute.get('origBounds') or attribute.get('bounds','')
    vals=list(map(float,re.findall(r'-?\d+(?:\.\d+)?',raw)))
    if len(vals)!=4:raise ValueError('INVALID_NATIVE_BOUNDS:'+raw)
    return [v/2 for v in vals]

def capture(codepath,folder,proof=None):
    folder=Path(folder);out=folder/'render';out.mkdir(exist_ok=True)
    project=N/'project'
    active=read(N/'ACTIVE_DEVICE.json')
    w,h=active['canvas']
    if 'pages' in folder.relative_to(N).parts and folder.relative_to(N).parts[0]=='pages':
        assert (w,h)==viewport(folder.relative_to(N).parts[1]), 'WRONG_ACTIVE_VIEWPORT'
    root=project/'entry/src/main/ets/pages/Index.ets'
    root.write_text((N/'Index.template.ets').read_text().replace('CANVAS_WIDTH',str(w)).replace('CANVAS_HEIGHT',str(h)))
    shutil.copyfile(codepath,project/'entry/src/main/ets/pages/GeneratedScreen.ets')
    codehash=sha(codepath)
    result={'source_sha256':codehash,'backend':'ArkUI native HarmonyOS Emulator','time':now()}
    build=command([CLT/'bin/hvigorw','assembleHap','--mode','module','-p','module=entry@default','-p','product=default','-p','buildMode=debug','--parallel','--incremental'],folder/'build.log',150,project)
    save(folder/'BUILD.json',{k:v for k,v in build.items() if k!='output'})
    if build['returncode']:raise NativeFailure('build',build['output'][-12000:])
    hap=project/'entry/build/default/outputs/default/entry-default-unsigned.hap'
    if not hap.exists():raise NativeFailure('build','HAP_MISSING')
    shutil.copyfile(hap,folder/'app-unsigned.hap')
    result.update(hap_sha256=sha(hap),build_success=True)
    hdc(['shell','aa','force-stop','com.uniui.arkts60'],folder/'force-stop.log')
    install=hdc(['install',str(hap)],folder/'install.log',90)
    if 'success' not in install['output'].lower():raise NativeFailure('install',install['output'])
    launched=hdc(['shell','aa','start','-b','com.uniui.arkts60','-a','EntryAbility'],folder/'launch.log')
    if 'success' not in launched['output'].lower():raise NativeFailure('launch',launched['output'])
    time.sleep(2)
    token=codehash[:12]
    # Dump native UI Automation tree, including original (unclamped) bounds.
    remote='/data/local/tmp/uniui-'+token
    hdc(['shell','uitest','dumpLayout','-p',remote+'.json','-b','com.uniui.arkts60','-a'],folder/'dump-layout.log')
    hdc(['file','recv',remote+'.json',str(out/'NATIVE_LAYOUT.json')],folder/'recv-layout.log')
    raw=read(out/'NATIVE_LAYOUT.json');attrs=list(nodes(raw));ix={x['id']:x for x in attrs if x.get('id')}
    if 'benchmark-root' not in ix or box(ix['benchmark-root'])!=[0,0,w,h]:
        raise NativeFailure('page_ready','COMMON_NATIVE_VIEWPORT_MISMATCH')
    native_text=None
    if proof:
        log=hdc(['shell','hilog','-x'],folder/'native-hilog.log',45)['output']
        marker='UNIUI_LINE_'+proof['token']+'|'
        native_text={}
        for line in log.splitlines():
            if marker in line:
                value=line.split(marker,1)[1];ident,value=value.split('|',1)
                try:native_text[ident]=json.loads(value)
                except ValueError:pass
        expected=set(proof['trace_ids'])
        if not expected<=set(ix):raise NativeFailure('page_ready','MISSING_NATIVE_NODE_IDS:'+str(sorted(expected-set(ix))))
        missing={x['id'] for x in proof['text_trace']}-set(native_text)
        if missing:raise NativeFailure('native_measurement','MISSING_NATIVE_LINE_METRICS:'+str(sorted(missing)))
    shots=[];native_shots=[]
    for i in range(3):
        hdc(['shell','uitest','screenCap','-p',remote+'-'+str(i)+'.png'],folder/f'screen-{i}.log')
        full=out/f'full-{i}.png'
        hdc(['file','recv',remote+'-'+str(i)+'.png',str(full)],folder/f'recv-screen-{i}.log')
        with Image.open(full) as im:
            if im.size!=(2*w,2*h):raise NativeFailure('screenshot','NATIVE_SCREEN_SIZE_MISMATCH:'+str(im.size))
            native_shots.append(im.convert('RGB'))
            shots.append(native_shots[-1].resize((w,h),Image.Resampling.LANCZOS))
        if i<2:time.sleep(.25)
    stable=all(ImageChops.difference(shots[0],im).getbbox() is None for im in shots[1:])
    stable_native=all(ImageChops.difference(native_shots[0],im).getbbox() is None for im in native_shots[1:])
    # Keep a scorable output even when stability is false; flag it separately.
    shots[0].save(out/'GeneratedScreen.png')
    geos=[];fragments=[]
    if proof:
        geos=[{'id':ident,'box':box(ix[ident])} for ident in proof['trace_ids']]
        for item in proof['text_trace']:
            ident=item['id'];origin=box(ix[ident+'__ink'])
            lines=[[origin[0]+v[0]/2,origin[1]+v[1]/2,origin[0]+v[2]/2,origin[1]+v[3]/2] for v in native_text[ident]]
            fragments.append({'id':ident,'text':item['text'],'lineBoxes':lines,'clips':[],'native_measurement':'ArkUI TextController LayoutManager LineMetrics px; native Text origin from uitest origBounds'})
    leaves=[{'id':x.get('id',''),'type':x.get('type'),'text':x.get('text',''),'box':box(x)} for x in attrs if x.get('type') in ('Text','TextInput','SymbolGlyph','Checkbox')]
    overflow=[x for x in leaves if x['box'][0]<-.5 or x['box'][1]<-.5 or x['box'][2]>w+.5 or x['box'][3]>h+.5]
    result.update(typechecked=True,pageErrors=[],geometry_pass=not overflow,viewport_overflow=overflow,
                  diagnostics={'dslGeometry':geos,'dslTextFragments':fragments},
                  full_screen_px=[2*w,2*h],logical_size=[w,h],dpi=320,system_insets_px=[0,0,0,0],
                  transform={'source':'raw fullscreen PNG','output_size':[w,h],'resample':'Pillow LANCZOS','scale':.5,'no_image_registration_or_score_alignment':True},
                  stable=stable,stable_native_fullscreen=stable_native,screenshot_sha256=sha(out/'GeneratedScreen.png'),native_leaves=leaves,
                  renderer_identity='Native ArkUI API26; not IDE Previewer or WebView',source_dsl_unchanged=bool(proof))
    save(out/'GeneratedScreen.json',result)
    return result
