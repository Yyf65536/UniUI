"""Conservative, opt-in correction of explicit non-text DSL type conflicts."""
from copy import deepcopy
import math
import re


def normalize_explicit_tags(dsl):
    result=deepcopy(dsl);changes=[]
    for group in result['children']:
        for node in group['children']:
            props=node.get('properties',{})
            if node.get('type')!='text' or not isinstance(props,dict) or 'text' in props or node.get('children'):
                continue
            kind=evidence=None
            if all(isinstance(props.get(k),str) and props[k].strip() for k in ('name','iconType')):
                kind='icon';evidence={k:props[k]for k in ('name','iconType')}
            else:
                style=node.get('style',{});w,h=style.get('width'),style.get('height')
                valid=all(isinstance(x,(float,int)) and not isinstance(x,bool) and math.isfinite(x) and x>0 for x in (w,h))
                description=node.get('description','')
                # Declared thin decoration, not a guess at missing visible text.
                if (valid and min(w,h)<=4 and max(w,h)>=min(w,h)*4
                        and isinstance(description,str) and re.search(r'\b(underline|divider|separator)\b',description,re.I)
                        and isinstance(style.get('backgroundColor'),str) and style['backgroundColor'].strip()
                        and set(props)<= {'semantic_item'} and not any(k.startswith('font')or k in ('lineHeight','color')for k in style)):
                    kind='container';evidence={'description':description,'geometry':[w,h],'backgroundColor':style['backgroundColor']}
            if kind:
                changes.append({'id':node['id'],'before_type':'text','after_type':kind,'evidence':evidence})
                node['type']=kind
    return result,changes
