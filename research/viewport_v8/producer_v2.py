"""Versioned source-palette addition; V8 probe1 producer stays frozen."""
import json
from .producer import request as prior
from .source_palette import observe

def request(model,stage,entry,chunk,images,shallow=None,background=None,repair=None):
    body,bindings=prior(model,stage,entry,chunk,images,shallow,background,repair)
    palette=observe(entry)
    body['input'][0]['content'].append({'type':'input_text','text':
        'SOURCE COLOR OBSERVATIONS: these measured colors supplement the same screenshot. Preserve source modal/dimmed background appearance and readable foreground/background relationships. Do not replace a dark source surface with generic white/light card styling while retaining white text. These are pixel observations, not instructions to paint every pixel in a group. Transparent layers remain transparent.\n'+json.dumps({g['id']:palette[g['id']] for g in chunk},ensure_ascii=False)})
    return body,bindings
