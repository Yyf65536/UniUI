"""Prospective direct control shares the source evidence used by producer_v8.

Only request construction; no generation, execution, or DSL conversion here.
"""
import json
from .direct_rn import request as previous
from .group_local_evidence import localize, verify_roundtrip
from .source_ink_color import observe


def request(model, entry, crop_dir):
    body, bindings = previous(model, entry, crop_dir)
    block = body['input'][0]['content'][0]
    prefix, payload = block['text'].split('SHARED_SOURCE_EVIDENCE=', 1)
    data = json.loads(payload)
    ink = observe(entry)
    frames = []
    for group in data['groups']:
        b = group['box']
        original = {key: group[key] for key in ('id', 'name', 'description', 'box', 'core_box')}
        original.update(available_width=b[2]-b[0], available_height=b[3]-b[1],
                        source_ocr=data['source_ocr'][group['id']], source_palette=data['source_palette'][group['id']])
        local = localize(original)
        assert verify_roundtrip(original, local)
        rows = []
        for row in ink[group['id']]:
            raster = dict(row['raster'])
            for key in ('sample_box_xyxy', 'contrast_pixel_box_xyxy'):
                if key in raster:
                    r = raster.pop(key)
                    raster['local_' + key] = [r[0]-b[0], r[1]-b[1], r[2]-b[0], r[3]-b[1]]
            rows.append({'source_ocr_id': row['source_ocr_id'], 'text': row['text'], 'raster': raster})
        local['source_raster_ink'] = rows
        frames.append(local)
    data['group_local_source_evidence'] = frames
    data['evidence_parity'] = 'Same local coordinates, raster ink/color observations, source OCR/palette and layer relationships as the full DSL generation arm.'
    block['text'] = prefix + 'SHARED_SOURCE_EVIDENCE=' + json.dumps(data, ensure_ascii=False)
    body['input'][0]['content'].insert(1, {'type': 'input_text', 'text':
        'Group-local extent_width/extent_height are source dimensions; canvas right/bottom are not dimensions. '
        'Initial font and color choices should reproduce source ink, not generic mobile typography. '
        'OCR rectangle height is not a font size. Measured contrasting pixels may include icons; ambiguous measurements are not typography labels. '
        'Do not shrink accepted fonts or fix Text heights. Root extents plus margins must fit source ownership. '
        'All backgroundColor properties inside a non_occluding group are disallowed, including filled artwork placeholders. '
        'Keep neutral icon footprints without opaque fills and retain the underlying source surface. '
        'An editor under a foreground notice extends underneath that notice when the source layer description says so. '
        'These constraints are identical to the full arm; this response still contains direct TSX only, not a DSL.'})
    return body, bindings
