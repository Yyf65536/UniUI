"""Report current intrinsic text width for an exact source line that wraps."""
from pathlib import Path
import subprocess
from viewport_v4.common import read,save,sha
from .color_diagnostics_v11 import diagnostics as previous


def diagnostics(case,screenshot,cache,node):
    result=previous(case,screenshot,cache,node)
    if not result.get('dom_wrap_additions'):
        return result
    output=cache/'DOM_INTRINSIC.json'
    script=Path(__file__).with_name('capture_intrinsic_v13.cjs')
    if not output.exists():
        subprocess.run([node,str(script),str(screenshot.parent.parent/'index.html'),str(cache/'DOM_SOURCE.json'),str(output),*map(str,case['entry']['receipt']['canvas'])],check=True,timeout=90)
    measured=read(output)
    from viewport_v8.source_layout import norm
    for gid,errors in result['groups'].items():
        for error in errors:
            if error.get('kind')!='source_single_line_wrapped':
                continue
            found=[r for r in measured['rows'] if r['group']==gid and r['key']==norm(error['text'])]
            if len(found)!=1 or not found[0]['intrinsic']['font_homogeneous_inline_content']:
                continue
            error['current_intrinsic_text_metrics']=found[0]['intrinsic']
            error['guidance'] += (' The intrinsic metrics measure your ACTUAL current text, including its spaces, '
                'at the current browser font and weight. The minimum border-box width includes current padding, borders '
                'and2px rounding tolerance. Do not reuse the source OCR ink width as a CSS box width: OCR may omit spaces. '
                'Choose source-supported font size/family and sufficient width together, preserve the source alignment, '
                'and fix the containing track if necessary. Do not merely move later content below an accidental wrap.')
    result['intrinsic_bindings']={str(f):sha(f) for f in (script,output,Path(__file__).resolve())}
    return result
