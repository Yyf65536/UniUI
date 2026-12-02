"""Typed, executable hierarchy for the paper-alignment pilot.

Group bounds constrain the shallow layout; local nodes use real flex layout.
No per-leaf absolute positioning, screenshot embedding, or TSX from the model.
Unsupported layouts fail explicitly rather than being silently flattened.
"""
from copy import deepcopy
import hashlib
import json
import math
import re

KINDS={'column','row','text','button','input','icon','checkbox','separator'}
ICONS={'arrow-back','chevron-left','arrow-drop-down','search','add','info-outline','check','close','person-outline'}
NUMERIC={'width','minWidth','maxWidth','height','minHeight','flex','gap','padding','paddingTop','paddingBottom','paddingLeft','paddingRight',
         'marginTop','marginBottom','marginLeft','marginRight','borderWidth','borderBottomWidth','borderRadius','fontSize','lineHeight'}
COLORS={'backgroundColor','color','borderColor','borderBottomColor'}
ENUMS={'alignItems':{'flex-start','center','flex-end','stretch'},'alignSelf':{'flex-start','center','flex-end','stretch'},
       'justifyContent':{'flex-start','center','flex-end','space-between','space-around'},
       'textAlign':{'left','center','right'},'fontWeight':{'normal','bold','100','200','300','400','500','600','700','800','900'},
       'textDecorationLine':{'none','underline'},'flexWrap':{'wrap','nowrap'},'fontFamily':{'system','serif','monospace'}}


def need(condition,message):
    if not condition:raise ValueError(message)


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def groups_native(raw, native_size, canvas):
    need(isinstance(raw,list) and 1<=len(raw)<=12,'GROUP_COUNT')
    sx,sy=canvas[0]/native_size[0],canvas[1]/native_size[1]
    rows=[]
    for i,g in enumerate(raw):
        b=[g['boundingBox'][k] for k in ('x1','y1','x2','y2')]
        need(all(type(v) in (int,float) and math.isfinite(v) for v in b),'GROUP_FINITE')
        need(0<=b[0]<b[2]<=native_size[0] and 0<=b[1]<b[3]<=native_size[1],'GROUP_BOUNDS')
        rows.append({'id':f'g{i+1:02d}','name':g['name'],'description':g.get('explanation',''),
                     'native_box':b,'box':[round(b[0]*sx,4),round(b[1]*sy,4),round(b[2]*sx,4),round(b[3]*sy,4)]})
    return sorted(rows,key=lambda r:(r['box'][1],r['box'][0]))


def validate_shallow(value,groups):
    need(isinstance(value,dict) and set(value)=={'schema','background','groups'},'SHALLOW_FIELDS')
    need(value['schema']=='uniui-shallow-v2','SHALLOW_SCHEMA')
    bg=value['background']
    need(isinstance(bg,dict) and set(bg)<= {'color','gradient'},'BACKGROUND')
    need(re.fullmatch(r'#[0-9a-fA-F]{6}',bg.get('color','')) is not None,'BACKGROUND_COLOR')
    if 'gradient' in bg:
        gr=bg['gradient'];need(set(gr)=={'colors','locations'},'GRADIENT_FIELDS')
        need(2<=len(gr['colors'])<=6 and len(gr['colors'])==len(gr['locations']),'GRADIENT_COUNT')
        need(all(re.fullmatch(r'#[0-9a-fA-F]{6}',c) for c in gr['colors']),'GRADIENT_COLOR')
        need(all(type(x) in (int,float) and 0<=x<=1 for x in gr['locations']) and gr['locations']==sorted(gr['locations']),'GRADIENT_LOCATION')
    need(isinstance(value['groups'],list) and len(value['groups'])==len(groups),'SHALLOW_COMPLETE_GROUPS')
    expected={g['id'] for g in groups};ids=set();names=set()
    for g in value['groups']:
        need(set(g)=={'id','component','role','layout'},'SHALLOW_GROUP_FIELDS')
        need(g['id'] in expected and g['id'] not in ids,'SHALLOW_GROUP_ID');ids.add(g['id'])
        need(isinstance(g['role'],str) and g['role'].strip(),'SHALLOW_ROLE')
        need(re.fullmatch(r'[A-Z][A-Za-z0-9]{2,45}',g['component']) is not None and g['component'] not in names,'COMPONENT_NAME');names.add(g['component'])
        need(g['component'] not in {'View','Text','TextInput','Pressable','MaterialIcons','LinearGradient','GeneratedScreen','Props','Platform','React'},'RESERVED_COMPONENT_NAME')
        need(g['layout'] in ('row','column'),'SHALLOW_LAYOUT')
    return deepcopy(value)


def validate_node(node,ids=None,depth=0):
    ids=set() if ids is None else ids
    need(depth<=10 and isinstance(node,dict),'NODE_DEPTH')
    need(set(node)<= {'id','kind','role','style','children','text','icon','placeholder','value','action','disabled','checked','keyboardType','secureTextEntry','layout','placeholderColor'},'NODE_FIELDS')
    ident=node.get('id');kind=node.get('kind')
    need(isinstance(ident,str) and re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,63}',ident) and ident not in ids,'NODE_ID');ids.add(ident)
    need(len(ids)<=250 and kind in KINDS,'NODE_KIND_OR_COUNT')
    need(isinstance(node.get('role'),str) and node['role'].strip(),'NODE_ROLE')
    style=node.get('style',{});need(isinstance(style,dict),'NODE_STYLE')
    for k,v in style.items():
        need(k in NUMERIC|COLORS|set(ENUMS),'STYLE_UNSUPPORTED:'+k)
        if k in {'width','minWidth','maxWidth'} and isinstance(v,str):
            need(re.fullmatch(r'(?:100|[0-9]{1,2})(?:\.[0-9]+)?%',v) is not None and 0<float(v[:-1])<=100,'STYLE_PERCENT:'+k)
        elif k in NUMERIC:
            need(type(v) in (int,float) and math.isfinite(v) and v>=0,'STYLE_NUMERIC:'+k)
            if k in {'width','height','fontSize','lineHeight'}:need(v>0,'STYLE_POSITIVE:'+k)
        elif k in COLORS:need(isinstance(v,str) and re.fullmatch(r'#[0-9a-fA-F]{6}',v),'STYLE_COLOR:'+k)
        else:need(v in ENUMS[k],'STYLE_ENUM:'+k)
    allowed={'text':{'text'},'button':{'action','disabled','layout'},'input':{'placeholder','value','placeholderColor','disabled','keyboardType','secureTextEntry'},'icon':{'icon'},'checkbox':{'action','disabled','checked'}}
    need(set(node)-{'id','kind','role','style','children'} <= allowed.get(kind,set()),'KIND_SPECIFIC_FIELDS')
    children=node.get('children',[]);need(isinstance(children,list),'CHILDREN')
    if kind in ('row','column','button'):
        need(children and 'text' not in node,'CONTAINER_CHILDREN')
    else:need(not children,'LEAF_CHILDREN')
    if kind=='text':need(isinstance(node.get('text'),str) and node['text'],'TEXT')
    if kind in ('text','input'):
        need(all(k in style for k in ('fontSize','lineHeight','color')),'TYPOGRAPHY_REQUIRED')
        need(style['lineHeight']>=style['fontSize'],'LINE_HEIGHT')
    if kind=='button':need(node.get('layout') in ('row','column'),'BUTTON_LAYOUT_REQUIRED')
    if 'placeholderColor' in node:need(kind=='input' and isinstance(node['placeholderColor'],str) and re.fullmatch(r'#[0-9a-fA-F]{6}',node['placeholderColor']),'PLACEHOLDER_COLOR')
    if kind=='input':
        need(isinstance(node.get('placeholder',''),str) and isinstance(node.get('value',''),str),'INPUT_TEXT')
        need(node.get('keyboardType','default') in {'default','phone-pad','numeric','email-address'},'KEYBOARD')
    if kind=='icon':need(node.get('icon') in ICONS,'ICON')
    for k in ('disabled','checked','secureTextEntry'):
        if k in node:need(type(node[k]) is bool,'BOOLEAN:'+k)
    if 'action' in node:need(isinstance(node['action'],str) and re.fullmatch(r'[A-Za-z][A-Za-z0-9_.-]{0,60}',node['action']),'ACTION_ID')
    for child in children:validate_node(child,ids,depth+1)
    return ids


def merge(shallow,local,groups,canvas):
    validate_shallow(shallow,groups)
    need(isinstance(local,dict) and set(local)=={'locals'} and isinstance(local['locals'],list),'LOCAL_ENVELOPE')
    roots={};ids=set()
    for item in local['locals']:
        need(isinstance(item,dict) and set(item)=={'group_id','root'},'LOCAL_FIELDS')
        need(item['group_id'] not in roots,'DUPLICATE_GROUP')
        validate_node(item['root'],ids)
        roots[item['group_id']]=item['root']
    need(set(roots)=={g['id'] for g in groups},'LOCAL_COMPLETE_GROUPS')
    plan={g['id']:g for g in shallow['groups']};components=[]
    # Group-level row bands preserve horizontally aligned groups. Overlapping
    # vertical bands are unsupported rather than converted into absolute leaves.
    bands=[]
    for g in groups:
        y1,y2=g['box'][1],g['box'][3]
        match=next((b for b in bands if abs(b['top']-y1)<3 and abs(b['bottom']-y2)<3),None)
        if match:match['groups'].append(g)
        else:bands.append({'top':y1,'bottom':y2,'groups':[g]})
    bands.sort(key=lambda b:b['top']);end=0
    for band in bands:
        need(band['top']>=end-0.5,'OVERLAPPING_GROUP_BANDS_UNSUPPORTED')
        band['gap']=max(0,band['top']-end);end=band['bottom']
        band['groups'].sort(key=lambda g:g['box'][0]);xend=0
        for g in band['groups']:
            need(g['box'][0]>=xend-0.5,'OVERLAPPING_GROUPS_UNSUPPORTED');xend=g['box'][2]
            info=plan[g['id']];root=roots[g['id']]
            need(root['kind']==info['layout'],'LOCAL_SHALLOW_LAYOUT_MISMATCH:'+g['id'])
            components.append(dict(g,component=info['component'],role=info['role'],root=deepcopy(root)))
    return {'schema':'uniui-viewport-v2','canvas':list(canvas),'background':shallow['background'],
            'bands':bands,'components':components,'bindings':{'shallow_sha256':digest(shallow),'locals_sha256':digest(local),'groups_sha256':digest(groups)}}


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
        body+='<View style={{flexDirection:"row",flexShrink:0,marginTop:'+str(band['gap'])+',minHeight:'+str(band['bottom']-band['top'])+'}}>'
        prev=0
        for g in band['groups']:
            x1,y1,x2,y2=g['box'];left=(x1-prev)/cw*100;width=(x2-x1)/cw*100;prev=x2
            body+='<View testID={'+dump(g['id'])+'} style={{marginLeft:'+dump(f'{left:.6f}%')+',width:'+dump(f'{width:.6f}%')+',minHeight:'+str(y2-y1)+'}}><'+comps[g['id']]['component']+' onAction={onAction} onInput={onInput}/></View>'
        body+='</View>'
    bg=dsl['background'];background=''
    if 'gradient' in bg:
        gr=bg['gradient'];background='<LinearGradient pointerEvents="none" colors={'+dump(gr['colors'])+'} locations={'+dump(gr['locations'])+'} style={{position:"absolute",top:0,left:0,right:0,bottom:0}}/>'
    code+='export default function GeneratedScreen({onAction,onInput}:Props){const {width,height}=useWindowDimensions();return <View testID="uniform-viewport" style={{width,height,backgroundColor:'+dump(bg['color'])+'}}>'+background+body+'</View>;}\n'
    return code,{'dsl_sha256':digest(dsl),'node_count':len(traces),'node_trace':traces,'named_components':[c['component'] for c in dsl['components']],
          'layout':'nested flex hierarchy with source-derived ownership bands; no absolute leaves',
          'business_logic':'Input emits id/value; buttons and checkboxes emit action identifiers. Checkbox state is source-defined; app must supply its state transition. No inferred backend/navigation logic.',
          'backend':'React Native via Expo Web; native-device equivalence and general responsive behavior unproven'}

SPEC='''Return JSON only: {"locals":[{"group_id":"g01","root":NODE},...]}, each supplied group once.
NODE={"id":"unique_ascii_id","kind":"column|row|text|button|input|icon|checkbox|separator","role":"semantic responsibility","style":{...},...}.
row/column/button require children. button also REQUIRES layout:"row" or "column" (direction of its children). text requires text; input supports placeholder,value,placeholderColor(hex6),keyboardType(default|phone-pad|numeric|email-address),secureTextEntry; checkbox supports checked. button/checkbox support action identifier and disabled. separator is an empty styled View; express visible field baselines using borderBottomWidth or separator, based on source evidence. Checkbox renders a SINGLE styled border; do not add a second selection circle.
Styles: width,minWidth,maxWidth (positive pixels OR percentages e.g. "100%"); height,minHeight,flex,gap,padding,paddingTop/Bottom/Left/Right,marginTop/Bottom/Left/Right,borderWidth,borderBottomWidth,borderRadius,fontSize,lineHeight nonnegative pixels. Colors backgroundColor,color,borderColor,borderBottomColor hex6. alignItems/alignSelf flex-start|center|flex-end|stretch; justifyContent flex-start|center|flex-end|space-between|space-around; textAlign left|center|right; fontWeight normal|bold|100..900 as strings; textDecorationLine none|underline; flexWrap wrap|nowrap; fontFamily system|serif|monospace. Choose logical font family from visible evidence, not a fabricated exact font name.
text/input MUST give fontSize,lineHeight,color. No absolute positions, arbitrary code, image embedding, SVG, system bars, or unsupported style properties. Allowed icons: arrow-back,chevron-left,arrow-drop-down,search,add,info-outline,check,close,person-outline.
Use the canonical scale, NOT native pixels. Each root occupies its supplied OWNERSHIP REGION, which includes context beyond the original core group. Root kind must match shallow layout. Prefer root width:"100%" and relative widths for fill/centering; preserve actual nested rows/columns, gaps, and padding. Empty context above/below core must be represented by local spacing; do not move content to the region's top just because it is the crop top. Region core_box remains a hint, not a hard clipping boundary. Recover baselines and complete labels inside the region. Do not duplicate a neighboring group's content. Preserve every visible label, placeholder vs value, color and selected/disabled state. OCR/UIED can be wrong; images take precedence. Do not invent truncated content outside the viewport. No generic fixed text heights.'''
