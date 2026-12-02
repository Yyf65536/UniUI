"""Opt-in common syntax/type repairs. Never repairs visual layout or content."""
import json
import subprocess


def normalize_tsx(source, root, include_symbols=False):
    rules = ['fix_jsx_text', 'fix_material_brand', 'fix_missing_string_fields']
    if include_symbols:
        rules += ['fix_svg_text_import', 'fix_icon_glyph_type',
                  'fix_noop_const_void', 'fix_absolute_fill_object']
    script = """
const fs=require('node:fs');let code=fs.readFileSync(0,'utf8');const edits=[];
for(const name of JSON.parse(process.argv[1])) {
 const result=require('./scripts/'+name+'.cjs').repair(code);
 edits.push({rule_set:name,edits:result.edits});code=result.code;
}
process.stdout.write(JSON.stringify({code,edits}));
"""
    result=subprocess.run(['node','-e',script,json.dumps(rules)],input=source,cwd=root,text=True,capture_output=True,check=True,timeout=20)
    return json.loads(result.stdout)
