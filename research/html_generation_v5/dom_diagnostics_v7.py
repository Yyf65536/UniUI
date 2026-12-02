"""Catch source single-line wrapping that screenshot OCR cannot match anymore."""
from collections import defaultdict
from pathlib import Path
import subprocess
from viewport_v4.common import read,save,sha
from viewport_v4.live import ocr_evidence
from viewport_v8.source_layout import norm,union
from paper_pipeline_html_v1.generation_validate_v4 import diagnostics as previous


def diagnostics(case,screenshot,cache,node):
    result=previous(case,screenshot,cache)
    entry=case['entry'];evidence=ocr_evidence(entry)
    unique={}
    for gid,rows in evidence.items():
        grouped=defaultdict(list)
        for row in rows:
            key=norm(row['text'])
            if len(key)>=4:grouped[key].append(row)
        unique[gid]=[dict(r[0],key=k) for k,r in grouped.items() if len(r)==1]
    input_file=cache/'DOM_SOURCE.json';output=cache/'DOM_TEXT.json'
    if input_file.exists():assert read(input_file)==unique
    else:save(input_file,unique)
    if not output.exists():
        subprocess.run([node,str(Path(__file__).with_name('capture_text_v7.cjs')),str(screenshot.parent.parent/'index.html'),str(input_file),str(output),*map(str,entry['receipt']['canvas'])],check=True,timeout=90)
    measured=read(output);matches=defaultdict(list)
    for row in measured['rows']:matches[(row['group'],row['key'])].append(row)
    additions=[]
    for gid,rows in unique.items():
        for source in rows:
            found=matches[(gid,source['key'])]
            if len(found)!=1:continue
            rendered=found[0];lines=rendered['lines']
            # Reliable missing diagnostic: an exact source line became several
            # DOM lines. Position/width-only OCR feedback remains unchanged.
            if len(lines)<=1:continue
            box=union(lines);a=source['canonical_box']
            error=max(abs((a[i]+a[i+2]-box[i]-box[i+2])/2) for i in (0,1))
            record=dict(kind='source_single_line_wrapped',text=source['text'],source_xyxy=a,
                preview_xyxy=box,preview_line_boxes=lines,expected_lines=1,actual_lines=len(lines),
                center_error=error,preview_style=rendered['style'],preview_ancestor_boxes=rendered['ancestors'][:5],
                guidance='Preserve the complete source single line. Correct the containing track width and font metrics together; do not clip or omit text.')
            additions.append(dict(group=gid,**record))
            result['groups'][gid].insert(0,record)
    result.update(dom_bindings={str(f):sha(f) for f in (input_file,output,Path(__file__).resolve(),Path(__file__).with_name('capture_text_v7.cjs'))},dom_wrap_additions=additions,
                  selection='Fixed source OCR geometry plus exact source-line DOM wrapping. Same algorithm on both arms. No generated style changes or image-quality selection.')
    return result
