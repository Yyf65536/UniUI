"""Prospective source ink evidence, not used by frozen development12."""
import json
from .producer_v7 import request as previous
from .source_ink_color import observe


def request(model, stage, entry, chunk, images, shallow=None, background=None, repair=None):
    body, bindings = previous(model, stage, entry, chunk, images, shallow, background, repair)
    if stage == 'local':
        evidence = observe(entry)
        block = body['input'][0]['content'][0]
        prefix, payload = block['text'].split('SOURCE_AND_PLAN=', 1)
        data = json.loads(payload)
        for group in data['groups']:
            x, y = group['canvas_context_only']['group_origin_xy']
            rows = []
            for row in evidence[group['id']]:
                raster = dict(row['raster'])
                for key in ('sample_box_xyxy', 'contrast_pixel_box_xyxy'):
                    if key in raster:
                        b = raster.pop(key)
                        raster['local_' + key] = [b[0]-x, b[1]-y, b[2]-x, b[3]-y]
                rows.append({'source_ocr_id': row['source_ocr_id'], 'text': row['text'], 'raster': raster})
            group['source_raster_ink'] = rows
        block['text'] = prefix + 'SOURCE_AND_PLAN=' + json.dumps(data, ensure_ascii=False)
        body['input'][0]['content'].insert(1, {'type': 'input_text', 'text':
            'SOURCE TYPOGRAPHY EVIDENCE: OCR rectangles often include blank margins and are NOT font sizes. '
            'source_raster_ink measures contrasting source pixels before generation. For status=measured, '
            'use its tight ink width/height with the crop to infer the initial source typography; icons can be included. '
            'For ambiguous measurements, rely on the source crop and do not derive a font size from the reported box. '
            'The high-contrast foreground color is also source evidence: a dimmed background does not imply white text; '
            'preserve the observed foreground polarity rather than choosing a generic dark theme. '
            'Do not set fontSize equal to OCR height by default. Do not shrink accepted output fonts to fit. '
            'The measured pixel union is evidence, not a hard Text height or a request for clipping.'})
    return body, bindings
