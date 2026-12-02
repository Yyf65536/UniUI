"""V19 inline runs map to nested RN Text, retaining a single paragraph."""
import json
from copy import deepcopy
from viewport_v2.dsl import need,digest
from .rich_text_v19 import validate_node, check_local
from viewport_v3.contracts import check_shallow
from viewport_v4.topology import validate

def compose(shallow,local,pre):
    validate(pre['topology'],pre['groups'],pre['canvas'])
    for result in [check_shallow(shallow,pre['groups']),check_local(local,shallow,pre['groups'])]:
        if not result['valid']:raise ValueError(result['issues'])
    roots={x['group_id']:x['root'] for x in local['locals']};plan={x['id']:x for x in shallow['groups']}
    components=[dict(g,root=deepcopy(roots[g['id']]),component=plan[g['id']]['component'],role=plan[g['id']]['role']) for g in pre['groups']]
    return {'schema':'uniui-viewport-v4','canvas':pre['canvas'],'background':shallow['background'],'components':components,
            'topology':pre['topology'],'bindings':{'shallow_sha256':digest(shallow),'local_sha256':digest(local),'source_sha256':digest(pre)}}

def compile_rn(dsl):
    need(dsl.get('schema')=='uniui-viewport-v4','UNIFIED_SCHEMA')
    dump=lambda x:json.dumps(x,ensure_ascii=False,separators=(',',':'))
    traces=[];typography_lowering=[]
    inherited_keys={'fontFamily','fontSize','fontWeight','fontStyle','lineHeight','letterSpacing','color','textAlign'}
    def emit(n,ancestors,inherited=None):
        original_style=dict(n.get('style',{}));kind=n['kind'];ident=n['id'];inherited=dict(inherited or {})
        effective={**inherited,**{k:v for k,v in original_style.items() if k in inherited_keys}}
        if kind in ('text','input'):
            style={**inherited,**original_style}
        elif kind=='icon':
            style={**{k:v for k,v in inherited.items() if k in ('fontSize','color')},**original_style}
        else:
            style={k:v for k,v in original_style.items() if k not in inherited_keys}
            removed={k:v for k,v in original_style.items() if k in inherited_keys}
            if removed:typography_lowering.append(dict(node=ident,kind=kind,container_text_styles=removed,lowering='Inherited by descendant text/input; color also used by checkbox marks. Specified geometry, hierarchy and actions preserved; computed native text layout is not asserted unchanged.'))
        mark_color=effective.get('color','#444444')
        traces.append({'id':ident,'kind':kind,'ancestors':ancestors,'action':n.get('action')})
        if kind in ('row','column'):style={'flexDirection':kind,'flexShrink':0,**style}
        elif kind=='text':style={'flexShrink':1,**style}
        elif kind=='button':style={'flexDirection':n['layout'],**style}
        elif kind=='checkbox':style={'width':14,'height':14,'borderWidth':1,'borderRadius':7,'borderColor':'#888888','alignItems':'center','justifyContent':'center',**style}
        # RN flex:0 means inflexible sizing. RN-Web passes numeric0 as CSS
        # shorthand, whose zero basis plus our Text shrink default loses width.
        # Emit longhands explicitly; canonical DSL and all text stay unchanged.
        if style.get('flex') == 0:
            style.pop('flex');style.update(flexGrow=0,flexShrink=0,flexBasis='auto')
        font=style.pop('fontFamily',None)
        js=dump(style)
        if font in ('serif','monospace','sans-serif'):js=js[:-1]+(',' if style else '')+'fontFamily:FONT_FAMILY['+dump(font)+']}'
        props=f' testID={dump(ident)} style={{{js}}}'
        children=''.join(emit(c,[*ancestors,ident],effective) for c in n.get('children',[]))
        if kind=='text':
            if 'runs' not in n:return '<Text'+props+'>{'+dump(n['text'])+'}</Text>'
            run_js=[]
            for run in n['runs']:
                rs=dict(run['style']);rf=rs.pop('fontFamily',None)
                if rf=='system':rs['fontFamily']='System'
                js_run=dump(rs)
                if rf in ('serif','monospace','sans-serif'):
                    js_run=js_run[:-1]+(',' if rs else '')+'fontFamily:FONT_FAMILY['+dump(rf)+']}'
                run_js.append('<Text style={'+js_run+'}>{'+dump(run['text'])+'}</Text>')
            return '<Text'+props+'>'+''.join(run_js)+'</Text>' 
        if kind=='input':return '<TextInput'+props+' placeholder={'+dump(n.get('placeholder',''))+'} defaultValue={'+dump(n.get('value',''))+'} placeholderTextColor={'+dump(n.get('placeholderColor',style['color']))+'} onChangeText={(value)=>onInput?.('+dump(ident)+',value)} editable={'+dump(not n.get('disabled',False))+'} keyboardType={'+dump(n.get('keyboardType','default'))+'} secureTextEntry={'+dump(n.get('secureTextEntry',False))+'}/>'
        if kind=='icon':return '<MaterialIcons name={'+dump(n['icon'])+'} size={'+dump(style.get('fontSize',20))+'} color={'+dump(style.get('color','#222222'))+'}'+props+'/>'
        if kind=='checkbox':
            mark='<Text style={{fontSize:10,lineHeight:12,color:'+dump(mark_color)+'}}>✓</Text>' if n.get('checked') else ''
            return '<Pressable'+props+' accessibilityRole="checkbox" disabled={'+dump(n.get('disabled',False))+'} accessibilityState={{checked:'+dump(n.get('checked',False))+',disabled:'+dump(n.get('disabled',False))+'}} onPress={()=>onAction?.('+dump(n.get('action',ident))+')}>'+mark+'</Pressable>'
        if kind=='button':return '<Pressable'+props+' accessibilityRole="button" disabled={'+dump(n.get('disabled',False))+'} onPress={()=>onAction?.('+dump(n.get('action',ident))+')}>'+children+'</Pressable>'
        return '<View'+props+'>'+children+'</View>'
    code="import React from 'react';\nimport {View,Text,TextInput,Pressable,Platform,useWindowDimensions} from 'react-native';\nimport {MaterialIcons} from '@expo/vector-icons';\nimport {LinearGradient} from 'expo-linear-gradient';\ntype Props={onAction?:(id:string)=>void,onInput?:(id:string,value:string)=>void};\nconst FONT_FAMILY={'sans-serif':Platform.select({ios:'Arial',default:'sans-serif'}),serif:Platform.select({web:'\"Songti SC\", serif',ios:'Songti SC',default:'serif'}),monospace:Platform.select({ios:'Menlo',default:'monospace'})};\n"
    comps={c['id']:c for c in dsl['components']}
    for c in dsl['components']:
        validate_node(c['root']);code+='export function '+c['component']+'({onAction,onInput}:Props){return ('+emit(c['root'],[c['id']])+');}\n'
    def compose_node(n,parent,axis=None,previous=None):
        b=n['box'];style={'width':b[2]-b[0],'height':b[3]-b[1],'flexShrink':0}
        if axis is not None:
            style['marginLeft' if axis==0 else 'marginTop']=b[axis]-(previous if previous is not None else parent[axis])
            cross=1-axis;style['marginTop' if axis==0 else 'marginLeft']=b[cross]-parent[cross]
        if n['kind']=='group':
            return '<View testID={'+dump(n['id'])+'} style={'+dump(style)+'}><'+comps[n['id']]['component']+' onAction={onAction} onInput={onInput}/></View>'
        style['flexDirection']=n['kind'];a=0 if n['kind']=='row' else 1;prev=b[a];body=''
        for child in n['children']:
            body+=compose_node(child,b,a,prev);prev=child['box'][a+2]
        return '<View style={'+dump(style)+'}>'+body+'</View>'
    topology=dsl['topology'];body=compose_node(topology['flow'],[0,0,*dsl['canvas']])
    for i,layer in enumerate(topology['layers'],1):
        n=layer['node'];b=n['box']
        style={'position':'absolute','left':b[0],'top':b[1],'width':b[2]-b[0],'height':b[3]-b[1],'zIndex':i}
        body+='<View style={'+dump(style)+'}>'+compose_node(n,b)+'</View>'
    bg=dsl['background'];background=''
    if 'gradient' in bg:
        gr=bg['gradient'];background='<LinearGradient pointerEvents="none" colors={'+dump(gr['colors'])+'} locations={'+dump(gr['locations'])+'} style={{position:"absolute",top:0,left:0,right:0,bottom:0}}/>'
    code+='export default function GeneratedScreen({onAction,onInput}:Props){const {width,height}=useWindowDimensions();return <View testID="uniform-viewport" style={{width,height,backgroundColor:'+dump(bg['color'])+'}}>'+background+body+'</View>;}\n'
    return code,{'dsl_sha256':digest(dsl),'typography_lowering':typography_lowering,'canonical_dsl_changed':False,'node_count':len(traces),'node_trace':traces,'named_components':[c['component'] for c in dsl['components']],
          'layout':'nested source flow tree and explicitly reviewed group overlays; unchanged flex DSL leaves; no clipping',
          'business_logic':'Input emits id/value; buttons and checkboxes emit action identifiers. Checkbox state is source-defined; app must supply its state transition. No inferred backend/navigation logic.',
          'backend':'React Native via Expo Web; native-device equivalence and general responsive behavior unproven'}

