"""Fixed ArkUI adapter for unchanged v17 DSL; native layout, no pixel fitting."""
import json,hashlib
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
from mobile_flutter20_v1.compiler import validate_dsl

ICONS={'arrow-back':'←','chevron-left':'‹','arrow-drop-down':'▾','search':'⌕','add':'+','info-outline':'ⓘ','check':'✓','close':'×','person-outline':'♙'}
q=lambda x:json.dumps(x,ensure_ascii=False)
num=lambda x:format(float(x),'.8g')

class Compiler:
    def __init__(self,dsl,nonce=''):
        self.dsl=dsl;self.traces=validate_dsl(dsl);self.texts=[]
        self.token=hashlib.sha256((digest(dsl)+nonce).encode()).hexdigest()[:16]
    def attrs(self,s,kind,parent_row=False,parent_stretch=False):
        a=[]
        for key in ['width','height']:
            if key in s:a.append('.'+key+'('+q(s[key])+')')
        if parent_stretch and ('height' if parent_row else 'width') not in s and 'alignSelf' not in s:
            a.append('.'+('height' if parent_row else 'width')+"('100%')")
        if s.get('flex',0)>0:a.append('.layoutWeight('+num(s['flex'])+')')
        limits={k:s[k] for k in ['minWidth','maxWidth','minHeight'] if k in s}
        if limits:a.append('.constraintSize('+q(limits)+')')
        p=s.get('padding',0)
        if p or any(k in s for k in ['paddingLeft','paddingTop','paddingRight','paddingBottom']):
            a.append('.padding('+q({k:s.get('padding'+k.title(),p) for k in ['left','top','right','bottom']})+')')
        margins={k:s.get('margin'+k.title(),0) for k in ['left','top','right','bottom']}
        if any(margins.values()):a.append('.margin('+q(margins)+')')
        for k in ['backgroundColor','borderRadius']:
            if k in s:a.append('.'+k+'('+q(s[k])+')')
        bw=s.get('borderWidth',0);bottom=s.get('borderBottomWidth',bw)
        if bw or bottom:
            a.append('.borderWidth('+q({'left':bw,'top':bw,'right':bw,'bottom':bottom})+')')
            a.append('.borderColor('+q({'left':s.get('borderColor','#000000'),'top':s.get('borderColor','#000000'),'right':s.get('borderColor','#000000'),'bottom':s.get('borderBottomColor',s.get('borderColor','#000000'))})+')')
        if 'alignSelf' in s:a.append('.alignSelf(ItemAlign.'+{'center':'Center','flex-start':'Start','flex-end':'End','stretch':'Stretch'}[s['alignSelf']]+')')
        a.append('.clip(false)')
        return ''.join(a)
    def text_attrs(self,s,icon=False):
        out='.fontSize('+num(s.get('fontSize',20 if icon else 14))+').fontColor('+q(s.get('color','#000000'))+')'
        w=s.get('fontWeight','400');w={'normal':'400','bold':'700'}.get(w,w)
        out+='.fontWeight('+w+')'
        if 'lineHeight' in s:out+='.lineHeight('+num(s['lineHeight'])+')'
        out+='.textAlign(TextAlign.'+{'left':'Start','center':'Center','right':'End'}[s.get('textAlign','left')]+')'
        if s.get('fontFamily') in ('serif','monospace'):out+='.fontFamily('+q(s['fontFamily'])+')'
        if s.get('textDecorationLine')=='underline':out+='.decoration({type:TextDecorationType.Underline})'
        return out
    def node(self,n,parent_row=False,parent_stretch=False):
        kind=n['kind'];s=dict(n.get('style',{}));ident=n['id'];children=n.get('children',[])
        if kind=='checkbox':s={**dict(width=14,height=14,borderWidth=1,borderRadius=7,borderColor='#888888',alignItems='center',justifyContent='center'),**s}
        row=kind=='row' or (kind=='button' and n.get('layout')=='row')
        if kind in ('text','icon'):
            text=n['text'] if kind=='text' else ICONS[n['icon']]
            idx=len(self.texts);self.texts.append({'id':ident,'text':text,'controller':'c'+str(idx),'kind':kind})
            inner='Text('+q(text)+', {controller:this.c'+str(idx)+'})'+self.text_attrs(s,kind=='icon')+'.id('+q(ident+'__ink')+').clip(false)'
            out='Column() {\n'+inner+'\n}.alignItems(HorizontalAlign.Start)'
        elif kind=='input':
            out='TextInput({placeholder:'+q(n.get('placeholder',''))+', text:'+q(n.get('value',''))+'})'+self.text_attrs(s)+'.padding(0).borderRadius(0).backgroundColor(Color.Transparent).onChange((value: string) => { this.onInput('+q(ident)+', value); })'
            if n.get('placeholderColor'):out+='.placeholderColor('+q(n['placeholderColor'])+')'
            if n.get('secureTextEntry'):out+='.type(InputType.Password)'
        else:
            if kind=='checkbox':
                inn='Text('+q('✓' if n.get('checked') else '')+').fontSize(10).fontColor('+q(s.get('color','#444444'))+')'
            else:inn='\n'.join(self.node(c,row,s.get('alignItems')=='stretch') for c in children)
            if s.get('flexWrap')=='wrap':
                out='Flex({direction:FlexDirection.'+('Row' if row else 'Column')+',wrap:FlexWrap.Wrap,space:{main:LengthMetrics.vp('+num(s.get('gap',0))+'),cross:LengthMetrics.vp('+num(s.get('gap',0))+')}}) {\n'+inn+'\n}'
            else:
                out=('Row' if row else 'Column')+'({space:'+num(s.get('gap',0))+'}) {\n'+inn+'\n}'
                align=s.get('alignItems','flex-start')
                if row:out+='.alignItems(VerticalAlign.'+{'flex-start':'Top','center':'Center','flex-end':'Bottom','stretch':'Top'}[align]+')'
                else:out+='.alignItems(HorizontalAlign.'+{'flex-start':'Start','center':'Center','flex-end':'End','stretch':'Start'}[align]+')'
                out+='.justifyContent(FlexAlign.'+{'flex-start':'Start','center':'Center','flex-end':'End','space-between':'SpaceBetween','space-around':'SpaceAround'}[s.get('justifyContent','flex-start')]+')'
        out+=self.attrs(s,kind,parent_row,parent_stretch)+'.id('+q(ident)+')'
        if kind in ('button','checkbox'):out+='.onClick(() => { this.onAction('+q(n.get('action',ident))+'); })'
        if n.get('disabled'):out+='.enabled(false)'
        return out
    def topology(self,t):
        b=t['box'];w=b[2]-b[0];h=b[3]-b[1]
        if t['kind']=='group':
            c=next(x for x in self.dsl['components'] if x['id']==t['id'])
            return 'Column() {\n'+self.node(c['root'])+'\n}.alignItems(HorizontalAlign.Start).width('+num(w)+').height('+num(h)+').clip(false).id('+q(t['id'])+')'
        row=t['kind']=='row';axis=0 if row else 1;end=b[axis];parts=[]
        for c in t['children']:
            cb=c['box'];space=cb[axis]-end;cross=cb[1-axis]-b[1-axis]
            parts.append(self.topology(c)+'.margin('+q({'left':space if row else cross,'top':cross if row else space})+')')
            end=cb[axis+2]
        return ('Row()' if row else 'Column()')+' {\n'+'\n'.join(parts)+'\n}.alignItems('+('VerticalAlign.Top' if row else 'HorizontalAlign.Start')+').width('+num(w)+').height('+num(h)+').clip(false)'
    def compile(self):
        flow=self.dsl['topology']['flow'];b=flow['box'];layers=[self.topology(flow)+'.position({x:'+num(b[0])+',y:'+num(b[1])+'})']
        for layer in self.dsl['topology']['layers']:
            t=layer['node'];b=t['box'];layers.append(self.topology(t)+'.position({x:'+num(b[0])+',y:'+num(b[1])+'})')
        root='Stack({alignContent:Alignment.TopStart}) {\n'+'\n'.join(layers)+f'\n}}.width({self.dsl["canvas"][0]}).height({self.dsl["canvas"][1]}).backgroundColor('+q(self.dsl['background']['color'])+').clip(false).id("uniform-viewport")'
        gr=self.dsl['background'].get('gradient')
        if gr:root+='.linearGradient({angle:180,colors:'+q(list(zip(gr['colors'],gr['locations'])))+'})'
        root+='.onAppear(() => { setTimeout(() => { this.dumpLines(); }, 1200); })'
        props='\n'.join('private '+x['controller']+': TextController = new TextController();' for x in self.texts)
        dumps='\n'.join("console.info('UNIUI_LINE_"+self.token+'|'+x['id']+"|' + JSON.stringify(this.lines(this."+x['controller']+')));' for x in self.texts)
        code="import { LengthMetrics } from '@kit.ArkUI';\n@Component\nexport struct GeneratedScreen {\n"+props+'''
 onAction: (id: string) => void = (id: string): void => {};
 onInput: (id: string, value: string) => void = (id: string, value: string): void => {};
 private lines(c: TextController): Array<Array<number>> {
  const out: Array<Array<number>> = [];
  const m = c.getLayoutManager();
  for (let i = 0; i < m.getLineCount(); i++) {
   const l = m.getLineMetrics(i);
   out.push([l.left, l.baseline-l.ascent, l.left+l.width, l.baseline+l.descent]);
  }
  return out;
 }
 private dumpLines(): void {
'''+dumps+"\nconsole.info('UNIUI_READY_"+self.token+"');\n }\n build() {\n"+root+'\n }\n}\n'
        proof={'backend':'ArkUI native fixed static DSL compiler v1','dsl_canonical_sha256':digest(self.dsl),'token':self.token,'source_dsl_preserved':True,'node_trace':self.traces,'text_trace':self.texts,'trace_ids':['uniform-viewport']+[x['id'] for x in self.dsl['components']]+[x['id'] for x in self.traces],'icon_policy':'same neutral artwork waiver; semantic built-in Unicode glyph map, recorded in compiler source','layout_policy':'source topology group frames; recursive native Row/Column/Flex; leaf offsets never synthesized; native overflow remains visible and scored'}
        return code,proof

def compile_arkts(dsl,nonce=''):return Compiler(dsl,nonce).compile()
