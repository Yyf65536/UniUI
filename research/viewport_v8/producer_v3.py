"""Stage-isolated prompt revision. No change to accepted DSL constraints.

V8 development2 exposed a shallow response containing a whole local program.
Do not teach both output tasks in the same request. This revision is untested
online until separately frozen; existing development2 requests remain intact.
"""
import base64,json
from viewport_v4.common import sha
from viewport_v4.live import ocr_evidence
from viewport_v3_live.wire import shallow_schema
from .flat_wire import schema as local_schema
from .source_palette import observe

def request(model,stage,entry,chunk,images,shallow=None,background=None,repair=None):
    assert stage in ('shallow','local')
    evidence=ocr_evidence(entry);palette=observe(entry)
    groups=[]
    for g in chunk:
        b=g['box'];groups.append({k:g[k] for k in ('id','name','description','box','core_box')})
        groups[-1].update(available_width=b[2]-b[0],available_height=b[3]-b[1],source_ocr=evidence[g['id']],source_palette=palette[g['id']])
    common='Reconstruct the visible application viewport from the source screenshot. Coordinates and typography use canonical pixels. Preserve text, controls, component positions and source appearance, including dimmed backgrounds and readable text. Exact artwork/icon identity is waived; retain its footprint with a supported neutral placeholder. Ownership boxes are limits, not instructions to stretch or center all content. Source palette values are measured pixels, not instructions to flatten a group. Return only the JSON object required for THIS stage.'
    if stage=='shallow':
        instruction='SHALLOW STAGE ONLY: return exactly background and groups. Each requested group has ONLY component (name suffix), role and layout (row or column). Decide from source spatial hierarchy whether the root branches are beside or above/below each other. No style maps, child nodes, local program, TSX, groups_local or other fields. If fixed_background is provided, reproduce it exactly. Use gradient:null when absent. This request does not ask for detailed UI generation.'
        schema=shallow_schema(chunk,background)
        data={'stage':stage,'canvas':entry['preflight']['canvas'],'groups':groups,'fixed_background':background}
    else:
        instruction='''LOCAL STAGE ONLY: return groups with the exact requested IDs. Each group value has exactly style and nodes. The host creates the root with layout/role from the validated shallow plan. Never emit a root node. Each node has id, parent, kind, role, style and exactly the kind-specific schema fields. parent="root" attaches to the host root; other parents name row/column/button IDs. Sibling order follows the flat array. Never emit children arrays. Every container/button has at least one real child by parent reference. IDs are unique within a group; root is reserved.
Use one typed style object everywhere. Do not emit flexDirection in ANY style, including the GROUP ROOT: root direction comes from shallow.layout and child direction from kind or button.layout. No undeclared fields, numeric strings, CSS shorthands, paddingHorizontal/Vertical, auto margins, positions, clipping, ellipsis or fixed Text heights. Text/input/icon require explicit fontSize,lineHeight,color, with lineHeight>=fontSize. Optional kind fields use null as specified. Entire page at most250 canonical nodes, depth10. Neutral artwork rectangles use separator, never empty containers. Buttons retain actions; blank editable areas are inputs.
Budget actual text wrapping, icon/image footprints and padding/margins/gaps within each source region. Use source typography; never shrink fonts or remove content to fit. Preserve source branch order: headline above item is a column of rows. A badge beside an icon is not necessarily an extra full-height vertical row. Non-occluding overlay groups cannot have background fills; declared foreground notice layers must preserve the background editor. Produce only the requested local subtree data, no background or shallow program.'''
        schema=local_schema(chunk)
        data={'stage':stage,'canvas':entry['preflight']['canvas'],'groups':groups,'shallow':shallow,'typed_source_layers':entry['preflight']['topology']['layers']}
    content=[{'type':'input_text','text':common+'\n'+instruction+'\nSOURCE_AND_PLAN='+json.dumps(data,ensure_ascii=False)}]
    if repair:
        errors=[]
        for error in repair['errors']:
            e=dict(error)
            if isinstance(e.get('actual'),(list,dict)):e['actual_summary']={'type':type(e['actual']).__name__,'size':len(e.pop('actual'))}
            errors.append(e)
        content.append({'type':'input_text','text':'One structural correction only. Preserve valid content and typography. Fix these exact errors without adding unrelated stages.\n'+json.dumps({'previous_output':repair['previous_output'],'errors':errors},ensure_ascii=False)})
    bindings=[]
    for label,path in images:
        bindings.append({'label':label,'path':str(path),'sha256':sha(path)})
        content.extend([{'type':'input_text','text':label},{'type':'input_image','detail':'high','image_url':'data:image/png;base64,'+base64.b64encode(path.read_bytes()).decode()}])
    return {'model':model,'input':[{'role':'user','content':content}],'reasoning':{'effort':'low'},'max_output_tokens':16384,'store':False,
        'text':{'format':{'type':'json_schema','name':'uniui_'+stage,'strict':True,'schema':schema}}},bindings
