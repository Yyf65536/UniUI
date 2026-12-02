"""One source-owned group per call, retaining the executable Mobile hierarchy."""
from copy import deepcopy
import base64
import json
from pathlib import Path

from viewport_v2 import dsl
from viewport_v3.contracts import schema_errors
from viewport_v3.errors import parse_json
from viewport_v4.common import sha
from paper_pipeline_v1.requests import request
from paper_pipeline_v1.stage import validate_response
from paper_pipeline_html_v1.matched_form_recovery import validate as validate_html


def enable_typography():
    """Versioned additive fields supported directly by both existing emitters.

    Frozen files are never edited. Only explicitly started v5 processes register
    these two fields. No historical request/result is revalidated as a v5 pass.
    """
    dsl.NUMERIC.add('letterSpacing')
    dsl.ENUMS['fontStyle']={'normal','italic'}


COMMON = '''Reconstruct this source-owned functional group as part of the supplied page. Preserve visible content, controls, nested semantic organization, typography and geometry. The host owns its placement and outer dimensions; your output owns its contents. Source coordinates in source_and_plan are explicitly labeled local or viewport. Ledger coordinates are viewport pixels: subtract the group's origin for local placement.
First allocate the visible content rectangle inside the ownership frame. Preserve unused outer whitespace. A wide ownership box does not imply stretched or centered content. For every row, resolve child widths + gaps + borders + padding against its usable width; set a nested row's width explicitly when it is meant to span its parent. For repeated cards, use the observed common widths, row heights, internal header/body boundaries and fills. Do not replace measured card heights by natural text heights.
Keep full-width paragraphs above/below a partial-height side column. Introduce a nested row only for the actual interval where columns coexist. A heading spanning several columns belongs above their row. Avoid putting an entire article in a narrow track because an aside exists somewhere in the group.
Choose initial font family, weight, size, line height and tracking jointly with the available text width. The font table measures this HTML backend; width-matched sizes are hypotheses, not exact source fonts. Inspect glyph height and shape. Thin headings may need weight100/200/300; do not silently default all text to a regular or bold weight. A line that fits only after enlarging the font may instead have visible letter spacing. Preserve source-supported line breaks, paragraph intervals and list indentation. Use complete semantic paragraphs, with nested text roles where required, rather than one positioned node per OCR line.
Filled bars/cards must follow their source surface bounds. A narrow fill is not a full-group background. Preserve visible blue/black artwork placeholders as simple shapes with the same footprint. No screenshots, external assets, scripts, clipping, hidden overflow, omitted text or invented labels. OCR is imperfect: the source image is authoritative. Return only the exact JSON payload required by the schema.
'''

DSL = '''OUTPUT: exactly one object with style and nodes; no groups wrapper and no group ID field. The host binds this response to the requested group. style is the implicit root's inside-frame style, with no root width/height/margins. Its row/column layout is given by the shared shallow plan.
nodes is one FLAT list encoding a REAL hierarchical tree via parent. Each node has a unique id, parent ('root' or another declared container id), kind, role and style. Never emit a node named root, a children field, or nested nodes arrays. Order within a parent's subsequence is child order. Every row, column and button needs at least one child. For an artwork-only button/card, put a correctly sized separator child inside it; do not leave it childless. A genuine empty visual footprint is a separator.
Use the typed Mobile-compatible vocabulary in the schema. Text/input styles require fontSize, lineHeight and color. fontWeight is a STRING, such as "400". Only width/minWidth/maxWidth accept percentages; height is numeric pixels. fontFamily is system, serif or monospace. Text and input additionally support fontStyle normal/italic and nonnegative letterSpacing in pixels, both mapped directly by the HTML and RN backends. All parent links, text, actions and styles must be executable; no descriptive layout-plan fields.
'''

DIRECT = '''OUTPUT: exactly one object with html and background; no groups wrapper. html is a static fragment with inline CSS; the host positions it at the shared source frame. Use semantic HTML and CSS layout, including positioned elements where useful. background is a hex6 full-frame fill or null; narrower fills belong inside the fragment. No document wrapper, style tag, JavaScript, image, SVG, iframe, external URL or embedded asset. Preserve all text and controls. CSS typography, including font-style and letter-spacing, is available.
'''


def build(model, case, group, arm, repair=None, preview=None):
    gid=group['id']; entry=case['entry']
    shallow=json.loads(Path(case['shallow']).read_text())
    shallow=dict(shallow,groups=[g for g in shallow['groups'] if g['id']==gid])
    images=[('source viewport',Path(entry['receipt']['reference'])),(gid+' source crop',Path(case['crops'][gid]))]
    original,_=request(model,'local',entry,[group],images,shallow,
                       source_advances=json.loads(Path(case['source_advances']).read_text()))
    source=next(json.JSONDecoder().raw_decode(b['text'].split('SOURCE_AND_PLAN=',1)[1])[0]
                for b in original['input'][0]['content'] if 'SOURCE_AND_PLAN=' in b.get('text',''))
    if arm=='dsl':
        complete=original['text']['format']['schema']
        schema=deepcopy(complete['properties']['groups']['properties'][gid]);schema['$defs']=deepcopy(complete['$defs'])
        for prop in ('letterSpacing','fontStyle'):schema['properties']['style']['properties'].pop(prop,None)
        for definition in schema['$defs'].values():
            for variant in definition.get('anyOf',[]):
                props=variant.get('properties',{})
                if not props.get('kind') or props['kind'].get('enum',[None])[0] in ('text','input'):continue
                style=deepcopy(props['style'])
                if '$ref' in style:style=deepcopy(schema['$defs'][style['$ref'].split('/')[-1]])
                for prop in ('letterSpacing','fontStyle'):style.get('properties',{}).pop(prop,None)
                props['style']=style
    else:
        schema=dict(type='object',additionalProperties=False,required=['html','background'],properties={
            'html':dict(type='string',minLength=1),
            'background':dict(anyOf=[dict(type='string',pattern='^#[0-9a-fA-F]{6}$'),dict(type='null')])})
    ledger=dict(case['ledger'][gid],source_tracks=case['tracks'][gid])
    text=COMMON+(DSL if arm=='dsl' else DIRECT)+'\nSHARED_SOURCE_EVIDENCE='+json.dumps(dict(source_and_plan=source,layout_ledger=ledger),ensure_ascii=False,separators=(',',':'))
    content=[dict(type='input_text',text=text)];bindings=[]
    if preview is not None:images.append(('current generated preview, NOT the reference',Path(preview)))
    for label,file in images:
        bindings.append(dict(label=label,path=str(file),sha256=sha(file)))
        content.extend([dict(type='input_text',text=label),dict(type='input_image',detail='high',image_url='data:image/png;base64,'+base64.b64encode(file.read_bytes()).decode())])
    if repair is not None:
        content.append(dict(type='input_text',text='Use the remaining correction slot. Return the complete single-group payload with the recorded defects corrected. Preserve all source content and controls. Correct the ancestor widths, internal offsets, row heights and initial typography jointly; do not clip or omit content.\nCORRECTION='+json.dumps(repair,ensure_ascii=False,separators=(',',':'))))
    body=dict(model=model,input=[dict(role='user',content=content)],reasoning=dict(effort='low'),max_output_tokens=16384,store=False,
              text=dict(format=dict(type='json_schema',name='single_source_owned_group',strict=True,schema=schema)))
    return body,bindings,shallow


def decode(text, body, case, group, shallow, arm):
    value,errors=parse_json(text,'single_group_v5')
    if not errors:errors=schema_errors(value,body['text']['format']['schema'],'single_group_v5')
    if errors:return None,dict(valid=False,issues=errors)
    envelope=json.dumps(dict(groups={group['id']:value}),ensure_ascii=False)
    if arm=='dsl':
        _,report=validate_response(envelope,'local',case['entry'],[group],shallow)
        if report['pipeline_valid']:
            from paper_pipeline_html_v1.compiler import compile_html
            pre=deepcopy(case['entry']['preflight']);pre['groups']=[group]
            pre['topology']=dict(flow=dict(kind='group',id=group['id'],box=group['box'],core_box=group['core_box']),layers=[])
            try:compile_html(shallow,report['canonical'],pre)
            except (ValueError,AssertionError,KeyError) as error:
                report['pipeline_valid']=False
                report['issues'].append(dict(stage='html_compile',message=str(error)))
        return (report['canonical'] if report['pipeline_valid'] else None),dict(valid=report['pipeline_valid'],issues=report['issues'],host_bound_group=group['id'],payload_rewritten=False)
    result,error=validate_html(envelope,[group['id']])
    return (result if result is not None else None),dict(valid=result is not None,issues=[] if error is None else [error],host_bound_group=group['id'],payload_rewritten=False)
