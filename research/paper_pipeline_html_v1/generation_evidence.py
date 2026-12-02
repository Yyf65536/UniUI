"""Source-only ownership reconciliation and backend-specific generation evidence."""
from collections import defaultdict
from copy import deepcopy
import json
from pathlib import Path
import subprocess

from PIL import Image

from paper_source_rectangles_v1 import observe, for_group
from viewport_v4.common import ROOT, read, save, sha
from viewport_v4.live import ocr_evidence
from viewport_v4.topology import validate
from viewport_v8.source_layout import union
from .compact_ten import evidence_table, pixel_box
from .matched_ten import SOURCE, PREVIOUS


def intersection(a, b):
    return max(0, min(a[2], b[2])-max(a[0], b[0])) * max(0, min(a[3], b[3])-max(a[1], b[1]))


def reconcile(entry, rectangles):
    entry = deepcopy(entry)
    changes = []
    for rect in rectangles:
        box = rect['box']
        area = (box[2]-box[0])*(box[3]-box[1])
        if rect['flat_color_fraction'] < .8 or rect['color'] == '#ffffff':
            continue
        groups = entry['preflight']['groups']
        owners = [g for g in groups if intersection(box, g['box']) > 0]
        if len(owners) != 1 or intersection(box, owners[0]['box']) < .5*area:
            continue
        owner = owners[0]
        target = union([box, owner['box']])
        if target == owner['box'] or any(intersection(target, g['box']) > 0 for g in groups if g is not owner):
            continue
        trial = deepcopy(entry)
        table = {g['id']: g for g in trial['preflight']['groups']}
        revised = table[owner['id']]
        revised['box'] = target
        sx, sy = entry['receipt']['transform']['scale_xy']
        revised['native_box'] = [target[0]/sx, target[1]/sy, target[2]/sx, target[3]/sy]
        revised['region_rule'] = 'Source flat surface extends ownership only into unallocated space.'

        def update(node):
            if node['kind'] == 'group':
                node['box'] = table[node['id']]['box']
            else:
                for child in node['children']:
                    update(child)
                node['box'] = union([node['box']] + [c['box'] for c in node['children']])

        topology = trial['preflight']['topology']
        update(topology['flow'])
        for layer in topology['layers']:
            update(layer['node'])
        try:
            validate(topology, trial['preflight']['groups'], trial['preflight']['canvas'])
        except AssertionError:
            continue
        changes.append(dict(group=owner['id'], before=owner['box'], after=target, source_surface=rect))
        entry = trial
    return entry, changes


def prepare(output, node):
    output.mkdir(exist_ok=False)
    sources = read(SOURCE/'SOURCES.json')
    previous = read(PREVIOUS/'PROTOCOL.json')
    tasks, cases, bindings = [], {}, {}
    for page, item in sources.items():
        image = Image.open(item['entry']['receipt']['reference']).convert('RGB')
        rectangles = observe(image)
        entry, changes = reconcile(item['entry'], rectangles)
        folder = output/page
        folder.mkdir()
        crops, tracks = {}, {}
        evidence = ocr_evidence(entry)
        for group in entry['preflight']['groups']:
            gid = group['id']
            crop = folder/(gid+'.png')
            image.crop(pixel_box(group['box'])).save(crop)
            crops[gid] = str(crop)
            tracks[gid] = evidence_table(image, for_group(rectangles, group), group)
            for row in evidence[gid]:
                for family in ('system', 'serif', 'monospace'):
                    for weight in ('400', '600'):
                        if '\n' in row['text'] or '\r' in row['text'] or not row['text'].strip():
                            continue
                        ident = f"{page}:{gid}:{row['source_ocr_id']}:{family}:{weight}"
                        tasks.append(dict(id=ident, style=dict(fontFamily=family, fontSize=16, fontWeight=weight),
                                          lines=[dict(text=row['text'], source_ocr_id=row['source_ocr_id'],
                                                      group=gid, source_box=row['canonical_box'])]))
            bindings[str(crop)] = sha(crop)
        cases[page] = dict(entry=entry, crops=crops, tracks=tracks, ownership_changes=changes,
                           shallow=previous['cases'][page]['shallow'], source_advances=item['source_advances'],
                           source_rectangles=rectangles)
        for file in (entry['receipt']['reference'], entry['review']['ocr_path'], cases[page]['shallow'], item['source_advances']):
            bindings[str(file)] = sha(file)
    save(output/'FONT_TASKS.json', tasks)
    original = ROOT/'research/viewport_v8/measure_text_advance_v1.cjs'
    js = original.read_text()
    js = js.replace("const SYSTEM = '-apple-system,BlinkMacSystemFont,\"Segoe UI\",Roboto,Helvetica,Arial,sans-serif';", "const SYSTEM = 'system-ui';")
    js = js.replace("'\"Songti SC\", serif'", "'serif'")
    # Keep the script alongside the original so Node resolves the same browser package.
    script = Path(__file__).with_name('measure_html_generation_fonts.cjs')
    assert script.read_text() == js, 'FONT_MEASURER_NOT_FROZEN'
    subprocess.run([node, str(script), str(output/'FONT_TASKS.json'), str(output/'FONT_MEASUREMENTS.json')], check=True)
    measured = read(output/'FONT_MEASUREMENTS.json')
    fonts = defaultdict(list)
    for task, result in zip(tasks, measured['rows'], strict=True):
        assert task['id'] == result['id']
        box = task['lines'][0]['source_box']
        advance = result['lines'][0]['advance']
        if advance <= 0:
            continue
        style = task['style']
        key = ':'.join(task['id'].split(':')[:3])
        fonts[key].append([style['fontFamily'], style['fontWeight'], round(advance, 2),
                           round(16*(box[2]-box[0])/advance, 2)])
    for page, case in cases.items():
        evidence = ocr_evidence(case['entry'])
        ledger = {}
        for group in case['entry']['preflight']['groups']:
            gid, frame = group['id'], group['box']
            rows = evidence[gid]
            surfaces = [r for r in for_group(case['source_rectangles'], group)
                        if r['color'] != '#ffffff' and r['intersection_fraction'] >= .95
                        and (r['box'][2]-r['box'][0])*(r['box'][3]-r['box'][1]) < .8*(frame[2]-frame[0])*(frame[3]-frame[1])]
            anchors = [r['canonical_box'] for r in rows] + [r['box'] for r in surfaces]
            starts = []
            for row in sorted(rows, key=lambda r: r['canonical_box'][0]):
                box = row['canonical_box']
                if starts and abs(starts[-1]['x']-box[0]) <= 4:
                    starts[-1]['ocr_ids'].append(row['source_ocr_id'])
                    starts[-1]['max_line_width'] = max(starts[-1]['max_line_width'], box[2]-box[0])
                else:
                    starts.append(dict(x=box[0], max_line_width=box[2]-box[0], ocr_ids=[row['source_ocr_id']]))
            ledger[gid] = dict(ownership_xyxy=frame, content_envelope_xyxy=union(anchors) if anchors else None,
                              source_text_starts=starts, source_surfaces=surfaces,
                              font_hypotheses={str(r['source_ocr_id']): fonts[f"{page}:{gid}:{r['source_ocr_id']}"] for r in rows})
        case['ledger'] = ledger
    save(output/'SOURCES.json', cases)
    for file in (Path(__file__).resolve(), script, original, output/'FONT_TASKS.json', output/'FONT_MEASUREMENTS.json', output/'SOURCES.json'):
        bindings[str(file)] = sha(file)
    save(output/'BINDINGS.json', bindings)
