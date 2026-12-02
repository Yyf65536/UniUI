#!/usr/bin/env python3
"""Replay all 42 archived DSL probes using released validator sources; offline."""
from pathlib import Path
import sys,json,copy
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'research'),str(ROOT/'src')]
from viewport_v3.errors import parse_json
from viewport_v3.contracts import schema_errors,check_shallow
from viewport_v4.contracts import check_local
from viewport_v8.owned_root_wire import validate as owned_validate
from mobile_responses_v5.schema import canonicalize
from viewport_v8.pre_render import check as source_check
OUT=ROOT/'replication/dsl'
def read(p):return json.loads(p.read_text())
context=read(OUT/'examples/mobile_context.json')
groups=context['groups'];subsh=context['shallow'];entry=context['entry'];group=groups[0]
wire=read(OUT/'examples/mobile_local_recorded.json')
sublocal=read(OUT/'examples/mobile_local_canonical.json')
native_value=read(OUT/'examples/mobile_local_native.json')
mobile_schema=read(OUT/'schemas/mobile_local_wire.schema.json')
hs=read(OUT/'schemas/html_local_wire.schema.json')
inventory=read(OUT/'field_inventory.json')
checks=[]
def result(name,expected,valid,issues=None,layer="",note=""):
    row={"id":name,"expected_valid":expected,"actual_valid":valid,"passed":valid==expected,"layer":layer,"issues":issues or [],"note":note}
    checks.append(row)
    if not row["passed"]:raise AssertionError({k:v for k,v in row.items() if k!="issues"} | {"codes":[e.get("code") for e in row["issues"]]})
def validate_mobile(v):
    errors=schema_errors(v,mobile_schema,"recorded_mobile_wire")
    if errors:return False,errors
    report=owned_validate(v,groups,subsh,entry)
    return report["pipeline_valid"],report["issues"]
valid,errors=validate_mobile(wire);result("recorded_mobile_local",True,valid,errors,"wire+canonical+source")
assert canonicalize(native_value,mobile_schema)==wire
result("native_decode_identical",True,True,layer="declared optional-null transport")
native_errors=schema_errors(native_value,read(OUT/"schemas/mobile_local_native.schema.json"),"native_transport")
result("recorded_mobile_native_schema",True,not native_errors,native_errors,"native transport schema")
fresh=owned_validate(wire,groups,subsh,entry)["canonical"]
assert fresh==sublocal,"Canonical replay differs from saved accepted result"
result("canonical_replay_identical",True,True,layer="lossless lowering")
errors=schema_errors(read(OUT/"examples/html_local_recorded.json"),hs,"recorded_html_wire")
result("recorded_html_wire",True,not errors,errors,"wire only","Historical full validation retained separately; no new HTML render")
def mutation(name,expected,edit):
    v=copy.deepcopy(wire);edit(v)
    ok,errors=validate_mobile(v)
    None # mutation remains in memory
    result(name,expected,ok,errors,"wire+canonical+source","One changed field/link in a saved local response")
button=lambda v:v["groups"]["g04"]["nodes"][0]
label=lambda v:v["groups"]["g04"]["nodes"][1]
mutation("width_100_percent",True,lambda v:button(v)["style"].update(width="100%"))
mutation("width_zero_percent",False,lambda v:button(v)["style"].update(width="0%"))
mutation("width_over_100_percent",False,lambda v:button(v)["style"].update(width="100.1%"))
mutation("width_zero_pixels",False,lambda v:button(v)["style"].update(width=0))
mutation("height_percent_rejected",False,lambda v:button(v)["style"].update(height="100%"))
mutation("font_size_zero",False,lambda v:label(v)["style"].update(fontSize=0))
mutation("line_height_equal_font",True,lambda v:label(v)["style"].update(lineHeight=20))
mutation("line_height_below_font",False,lambda v:label(v)["style"].update(lineHeight=19))
mutation("font_weight_string",True,lambda v:label(v)["style"].update(fontWeight="600"))
mutation("font_weight_number",False,lambda v:label(v)["style"].update(fontWeight=600))
mutation("negative_margin",False,lambda v:button(v)["style"].update(marginLeft=-0.01))
mutation("model_owned_root_width",False,lambda v:v["groups"]["g04"]["style"].update(width=375))
mutation("unknown_style_field",False,lambda v:button(v)["style"].update(position="absolute"))
mutation("unknown_parent",False,lambda v:label(v).update(parent="missing"))
mutation("parent_cycle",False,lambda v:button(v).update(parent=button(v)["id"]))
mutation("duplicate_node_id",False,lambda v:label(v).update(id=button(v)["id"]))
mutation("empty_button",False,lambda v:v["groups"]["g04"]["nodes"].pop())
mutation("text_style_on_button",False,lambda v:button(v)["style"].update(fontSize=20))
mutation("mobile_sans_serif",False,lambda v:label(v)["style"].update(fontFamily="sans-serif"))
for n,expect in [(51,True),(52,False)]:
    def edit(v,n=n):
        ident="a"*n;button(v)["id"]=ident;label(v)["parent"]=ident
    mutation("wire_id_length_"+str(n),expect,edit)
for n,expect in [(61,True),(62,False)]:
    mutation("action_length_"+str(n),expect,lambda v,n=n:button(v).update(action="a"*n))
for name,text in [("duplicate_json_key",'{"style":{},"style":{}}'),("json_nan",'{"x":NaN}')]:
    _,errors=parse_json(text,"parser_probe")
    result(name,False,not errors,errors,"JSON parsing","Synthetic parser probe, not a generated result")
single_sh=copy.deepcopy(subsh);single_sh["groups"]=[x for x in single_sh["groups"] if x["id"]=="g04"]
single_group=[group]
def leaf(i):
    return {"id":"n"+str(i),"kind":"separator","role":"synthetic boundary-test node","style":{}}
def root(children):
    return {"locals":[{"group_id":"g04","root":{"id":"g04__root","kind":"row","role":"synthetic boundary test","style":{},"children":children}}]}
for total,expect in [(250,True),(251,False)]:
    v=root([leaf(i) for i in range(total-1)])
    c=check_local(v,single_sh,single_group)
    result("canonical_node_count_"+str(total),expect,c["valid"],c["issues"],"canonical only","Synthetic tree; no rendering or content-quality assertion")
for depth,expect in [(10,True),(11,False)]:
    n=leaf(depth)
    for i in range(depth-1,0,-1):
        n={"id":"n"+str(i),"kind":"row","role":"synthetic depth-test container","style":{},"children":[n]}
    c=check_local(root([n]),single_sh,single_group)
    result("canonical_depth_"+str(depth),expect,c["valid"],c["issues"],"canonical only","Root depth is zero")
for count,expect in [(2,True),(6,True),(7,False)]:
    s=copy.deepcopy(single_sh);s["background"]["gradient"]={"colors":["#ffffff"]*count,"locations":[i/(count-1) for i in range(count)]}
    c=check_shallow(s,single_group)
    result("gradient_stops_"+str(count),expect,c["valid"],c["issues"],"canonical shallow")
s=copy.deepcopy(single_sh);s["background"]["gradient"]={"colors":["#ffffff","#000000"],"locations":[1,0]}
c=check_shallow(s,single_group);result("gradient_unsorted",False,c["valid"],c["issues"],"canonical shallow")
for excess,expect in [(1.0,True),(1.001,False)]:
    v=copy.deepcopy(sublocal);g=v["locals"][0];g["root"]["style"]["width"]=group["box"][2]-group["box"][0]+excess
    c=source_check(v,entry)
    result("source_extent_plus_"+str(excess),expect,c["valid"],c["issues"],"source pre-render check only","Host-root diagnostic tolerance, not a model-writable root allowance")
# Extract the exact syntactic difference without modifying the experimental runtime.
for profile,expect in [("mobile",False),("html",True)]:
    s=inventory[profile]["node_styles"]["text"]
    test={"fontSize":20,"lineHeight":24,"color":"#ffffff","fontFamily":"sans-serif"}
    errors=schema_errors(test,s,profile+"_text_style")
    result(profile+"_font_profile_sans_serif",expect,not errors,errors,"recorded style schema")

expected=read(OUT/'checks/results.json')
assert len(checks)==42 and all(c['passed'] for c in checks)
assert [(c['id'],c['expected_valid'],c['actual_valid']) for c in checks]==[(c['id'],c['expected_valid'],c['actual_valid']) for c in expected['checks']]
print('42/42 DSL probes agree with archived expectations; zero model calls')
