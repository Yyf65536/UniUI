"""Prospective example for legal edge separators and source-sized tracks.

Same schema and canonical validation. Never used to relabel prior responses.
"""
import json
from .producer_v4 import request as previous

EDGE_EXAMPLE={'groups':{'g99':{'style':{'height':32},'nodes':[
    {'id':'stack','parent':'root','kind':'column','role':'example stack','style':{'width':'100%','height':32}},
    {'id':'divider','parent':'stack','kind':'separator','role':'example edge','style':{'width':'100%','height':.5,'backgroundColor':'#dddddd'}},
    {'id':'row','parent':'stack','kind':'row','role':'example content row','style':{'width':'100%','height':31.5,'alignItems':'center'}},
    {'id':'action','parent':'row','kind':'button','role':'example action','layout':'column','action':'example','disabled':None,'style':{}},
    {'id':'label','parent':'action','kind':'text','role':'example label','text':'Example','style':{'fontSize':12,'lineHeight':14,'color':'#222222'}}]}}}


def request(model,stage,entry,chunk,images,shallow=None,background=None,repair=None):
    body,bindings=previous(model,stage,entry,chunk,images,shallow,background,repair)
    content=body['input'][0]['content']
    if stage=='local':
        content.insert(2,{'type':'input_text','text':
            'LEGAL EDGE EXAMPLE ONLY, NOT SOURCE CONTENT: a visible single-side divider is a separator in a nested column, '
            'followed by the original content row. No borderTopWidth, borderTopColor, borderBottomWidth or borderBottomColor exists in the style schema. '
            'A zero-width edge needs no drawing. A nonzero source divider must retain its height and color using the separator primitive. '
            'Keep real children via parent links; never add nodes:[] or children:[] to individual nodes.\n'+json.dumps(EDGE_EXAMPLE,ensure_ascii=False)})
        content.insert(3,{'type':'input_text','text':
            'SOURCE-SIZED ALLOCATION: use canonical OCR text boxes to infer typography and line spacing before generation; '
            'do not default to larger mobile text. Preserve source text and fonts, do not shrink them to repair overflow. '
            'For a single label inside a transparent column, its track must account for actual text height and only source-observed blank space. '
            'Do not reserve an extra full-height badge row above an icon when the source badge sits beside its upper edge. '
            'Retain the icon footprint and every label/action. Group envelopes are ownership limits, not suggested content dimensions. '
            'For a non-occluding layer keep every descendant background absent; reproduce the underlying source surface on its owning group. '
            'A source dimmed background stays dimmed: never replace a measured dark underlying surface with generic light gray while retaining white foreground labels. '
            'Treat palette evidence and source crops together; do not paint over an editor or remove foreground notices.'})
    return body,bindings
