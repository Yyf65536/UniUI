"""Same typed hierarchy, factored schema and actionable structural feedback."""
from copy import deepcopy
import json
from viewport_v2 import dsl
from viewport_v3.contracts import schema_errors
from . import method as prior


def enable_typography():
    prior.enable_typography()
    dsl.ENUMS['fontFamily'].add('sans-serif')


GUIDE = '''
FONT TABLE: each candidate is [family, weight, measured single-line advance at16px, font size that matches the source OCR line width]. Candidates now include sans-serif (the browser's ordinary generic sans, Helvetica on this renderer) as well as system (system-ui), serif and monospace. Choose by source glyph shape, line width and glyph height together. Width alone cannot identify the font; OCR can omit spaces and punctuation. Letter spacing is measured in px per character. The layout uses border-box dimensions. Source OCR y values bound ink, not the top of the CSS line box; account for the chosen font's ascent and line-height leading when placing text.
OCR ink bounds are not container bounds. A line whose ink occupies248px can belong to a320px column; infer the column from neighboring content and surfaces, not from the ink width alone. Give a source single-line label enough usable width for its measured advance plus2px rounding tolerance. Do not accidentally wrap a line by assigning its exact OCR ink width as its box width. For a chosen family/weight, estimate advance = measured_advance_at16 * fontSize/16 + letterSpacing * character_count. If that exceeds the usable column width, resolve the parent allocation and font choice before emitting the group.
'''

DSL_GUIDE = '''
DSL CONTRACT REMINDERS: Never write flexDirection, display, position, top, left, flexShrink, opacity or overflow in style. Container kind row/column (or button.layout) already defines direction. Root style never has width, height or margins: use root padding for the source inset, or a sized nested container with nonnegative margins. All margin/padding/gap values are nonnegative. To move one child left/up relative to its siblings, reduce the shared ancestor's inset and indent the other children; do not use a negative margin. Text lineHeight must be at least fontSize. fontWeight is a quoted string.
FLOW EXAMPLE (syntax only, not source content): in a column root, a row occupying local x24..476 has width452 and marginLeft24; its two columns of160 and280 with gap12 exactly fill452. Put a 452-wide heading above that row if the heading spans both columns. For a product grid, first put the entire grid inside its observed inner-offset container, then put cards inside row containers; do not place cards directly at the ownership origin. Every colored header/body section keeps its own observed height even if its text is short. Nested widths include their own padding and borders, while margins and the parent gap are additional.
The shallow root direction is an outer-frame convention, not a requirement to put the whole group's content into that one row/column. If a row root contains full-width paragraphs plus a partial-height aside, place ONE full-width column inside root. Inside that column, put the full-width paragraphs, then a nested row with the narrower paragraph column and aside, then any later full-width paragraphs. Do not put a full-width article and an extra aside side-by-side directly under root: that adds their widths and moves the aside beyond its source boundary. Derive the nested row's widths from the two source text starts and the observed aside border.
Before returning, check every style key against the compact schema, every parent against the node list, and every row's total occupied width against its parent. Return the complete group without an explanatory plan.
'''


def factor_schema(schema):
    """Deduplicate identical style objects, preserving the accepted language."""
    result=deepcopy(schema);definitions=result['$defs'];known={}
    for variant in definitions['node']['anyOf']:
        style=variant['properties']['style'];signature=json.dumps(style,sort_keys=True)
        if signature not in known:
            name='node_style_'+str(len(known)+1);known[signature]=name;definitions[name]=deepcopy(style)
        variant['properties']['style']={'$ref':'#/$defs/'+known[signature]}
    definitions.pop('style',None)
    return result


def build(model,case,group,arm,repair=None,preview=None):
    body,bindings,shallow=prior.build(model,case,group,arm,repair,preview)
    first=body['input'][0]['content'][0]
    head,shared=first['text'].split('SHARED_SOURCE_EVIDENCE=',1)
    # Replace the superseded three-family sentence; both arms get the new table.
    head=head.replace('fontFamily is system, serif or monospace.','fontFamily is system, sans-serif, serif or monospace.')
    first['text']=head+GUIDE+(DSL_GUIDE if arm=='dsl' else '')+'\nSHARED_SOURCE_EVIDENCE='+shared
    if arm=='dsl':body['text']['format']['schema']=factor_schema(body['text']['format']['schema'])
    return body,bindings,shallow


def concise_errors(errors,schema):
    result=[]
    for error in errors:
        if error.get('code')=='SCHEMA_ANYOF' and isinstance(error.get('actual'),dict):
            actual=error['actual'];kind=actual.get('kind')
            variants=schema.get('$defs',{}).get('node',{}).get('anyOf',[])
            matched=[v for v in variants if v.get('properties',{}).get('kind',{}).get('enum')==[kind]]
            if len(matched)==1:
                branch=deepcopy(matched[0]);branch['$defs']=deepcopy(schema['$defs'])
                for child in schema_errors(actual,branch,'single_group_v6'):
                    child['path']=error['path']+child.get('path','');result.append(child)
                continue
        result.append(error)
    # Omit redundant whole-schema dumps, never alter output or validity.
    return [{k:v for k,v in e.items() if k in ('stage','code','path','actual','message') or (k=='expected' and not isinstance(v,(dict,list)))} for e in result]


def decode(text,body,case,group,shallow,arm):
    value,report=prior.decode(text,body,case,group,shallow,arm)
    if not report['valid']:
        report['issues']=concise_errors(report['issues'],body['text']['format']['schema'])
    return value,report
