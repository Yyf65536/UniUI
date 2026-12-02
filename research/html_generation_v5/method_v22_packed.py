"""Use exact factored evidence without changing the V22 output contract."""
import json
from .method_v22 import build as previous_build,decode,enable_typography
from .evidence_tables_v22 import encode,serial

GUIDE='''
PERCEPTION RECORD TABLES:
A __records_v22__ object encodes a list of records: fields gives ordered key paths, rows gives their values, and common gives key-path/value pairs shared by every record. Reconstruct each row by adding those common fields. __missing_v22__ means that field is absent, not zero or null. Nested table values use the same rule. Every original perception value is preserved; the tables only avoid repeated labels and repeated cautions.
source_ocr geometry is OCR-derived even when an inherited field name says ink. source_raster_ink and source_glyph_ink are pixel measurements with their stated confidence/limits. Use the screenshot for ambiguous observations. The output schema is unchanged: return the full ordinary group payload, never an evidence table.
'''


def build(model,case,group,arm,repair=None,preview=None):
    body,bindings,shallow=previous_build(model,case,group,arm,repair,preview)
    first=body['input'][0]['content'][0];head,shared=first['text'].split('SHARED_SOURCE_EVIDENCE=',1)
    first['text']=head+GUIDE+'\nSHARED_SOURCE_EVIDENCE='+serial(encode(json.loads(shared)))
    return body,bindings,shallow
