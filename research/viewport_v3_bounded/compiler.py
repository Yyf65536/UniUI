"""Compiler v3: ownership boxes are constraints, not expandable minimums.

Only the source-derived band/group wrapper height lowering changes. Model node
styles, text, hierarchy and event behavior use the unchanged v2 emitter. No
clipping, automatic scaling, truncation or per-leaf absolute coordinates.
"""
import json
from viewport_v2.dsl import need,digest,validate_node
from viewport_v3.pipeline import compose,evidence_binding
from viewport_v3.errors import ContractError,issue

def compile_rn(dsl):
    need(dsl.get('schema')=='uniui-viewport-v2','UNIFIED_SCHEMA')
    dump=lambda x:json.dumps(x,ensure_ascii=False,separators=(',',':'))
    traces=[]
    def emit(n,ancestors):
        style=dict(n.get('style',{}));kind=n['kind'];ident=n['id']
        traces.append({'id':ident,'kind':kind,'ancestors':ancestors,'action':n.get('action')})
        if kind in ('row','column'):style={'flexDirection':kind,'flexShrink':0,**style}
        elif kind=='text':style={'flexShrink':1,**style}
        elif kind=='button':style={'flexDirection':n['layout'],**style}
        elif kind=='checkbox':style={'width':14,'height':14,'borderWidth':1,'borderRadius':7,'borderColor':'#888888','alignItems':'center','justifyContent':'center',**style}
        font=style.pop('fontFamily',None)
        js=dump(style)
        if font in ('serif','monospace'):js=js[:-1]+(',' if style else '')+'fontFamily:FONT_FAMILY.'+font+'}'
        props=f' testID={dump(ident)} style={{{js}}}'
        children=''.join(emit(c,[*ancestors,ident]) for c in n.get('children',[]))
        if kind=='text':return '<Text'+props+'>{'+dump(n['text'])+'}</Text>'
        if kind=='input':return '<TextInput'+props+' placeholder={'+dump(n.get('placeholder',''))+'} defaultValue={'+dump(n.get('value',''))+'} placeholderTextColor={'+dump(n.get('placeholderColor',style['color']))+'} onChangeText={(value)=>onInput?.('+dump(ident)+',value)} editable={'+dump(not n.get('disabled',False))+'} keyboardType={'+dump(n.get('keyboardType','default'))+'} secureTextEntry={'+dump(n.get('secureTextEntry',False))+'}/>'
        if kind=='icon':return '<MaterialIcons name={'+dump(n['icon'])+'} size={'+dump(style.get('fontSize',20))+'} color={'+dump(style.get('color','#222222'))+'}'+props+'/>'
        if kind=='checkbox':
            mark='<Text style={{fontSize:10,lineHeight:12,color:'+dump(style.get('color','#444444'))+'}}>✓</Text>' if n.get('checked') else ''
            return '<Pressable'+props+' accessibilityRole="checkbox" disabled={'+dump(n.get('disabled',False))+'} accessibilityState={{checked:'+dump(n.get('checked',False))+',disabled:'+dump(n.get('disabled',False))+'}} onPress={()=>onAction?.('+dump(n.get('action',ident))+')}>'+mark+'</Pressable>'
        if kind=='button':return '<Pressable'+props+' accessibilityRole="button" disabled={'+dump(n.get('disabled',False))+'} onPress={()=>onAction?.('+dump(n.get('action',ident))+')}>'+children+'</Pressable>'
        return '<View'+props+'>'+children+'</View>'
    code="import React from 'react';\nimport {View,Text,TextInput,Pressable,Platform,useWindowDimensions} from 'react-native';\nimport {MaterialIcons} from '@expo/vector-icons';\nimport {LinearGradient} from 'expo-linear-gradient';\ntype Props={onAction?:(id:string)=>void,onInput?:(id:string,value:string)=>void};\nconst FONT_FAMILY={serif:Platform.select({web:'\"Songti SC\", serif',ios:'Songti SC',default:'serif'}),monospace:Platform.select({ios:'Menlo',default:'monospace'})};\n"
    comps={c['id']:c for c in dsl['components']}
    for c in dsl['components']:
        validate_node(c['root']);code+='export function '+c['component']+'({onAction,onInput}:Props){return ('+emit(c['root'],[c['id']])+');}\n'
    body='';cw=dsl['canvas'][0]
    for band in dsl['bands']:
        body+='<View style={{flexDirection:"row",flexShrink:0,marginTop:'+str(band['gap'])+',height:'+str(band['bottom']-band['top'])+'}}>'
        prev=0
        for g in band['groups']:
            x1,y1,x2,y2=g['box'];left=(x1-prev)/cw*100;width=(x2-x1)/cw*100;prev=x2
            body+='<View testID={'+dump(g['id'])+'} style={{marginLeft:'+dump(f'{left:.6f}%')+',width:'+dump(f'{width:.6f}%')+',flexShrink:0,height:'+str(y2-y1)+'}}><'+comps[g['id']]['component']+' onAction={onAction} onInput={onInput}/></View>'
        body+='</View>'
    bg=dsl['background'];background=''
    if 'gradient' in bg:
        gr=bg['gradient'];background='<LinearGradient pointerEvents="none" colors={'+dump(gr['colors'])+'} locations={'+dump(gr['locations'])+'} style={{position:"absolute",top:0,left:0,right:0,bottom:0}}/>'
    code+='export default function GeneratedScreen({onAction,onInput}:Props){const {width,height}=useWindowDimensions();return <View testID="uniform-viewport" style={{width,height,backgroundColor:'+dump(bg['color'])+'}}>'+background+body+'</View>;}\n'
    return code,{'dsl_sha256':digest(dsl),'node_count':len(traces),'node_trace':traces,'named_components':[c['component'] for c in dsl['components']],
          'layout':'nested flex hierarchy with fixed source ownership band heights; visible overflow is diagnosed, never clipped',
          'business_logic':'Input emits id/value; buttons and checkboxes emit action identifiers. Checkbox state is source-defined; app must supply its state transition. No inferred backend/navigation logic.',
          'backend':'React Native via Expo Web; native-device equivalence and general responsive behavior unproven'}


def compile_validated(shallow,local,groups,canvas,*,response_binding):
    expected=evidence_binding(groups,canvas)
    if response_binding!=expected:
        raise ContractError([issue('binding','EVIDENCE_BINDING_MISMATCH','/response_binding',expected,response_binding)])
    unified,normalization=compose(shallow,local,groups,canvas)
    code,proof=compile_rn(unified)
    return code,proof,normalization
