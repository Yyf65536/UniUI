"""Validated minimal wire example and explicit spacer/parent field guidance.

No online claim: this is a separately versioned candidate after development3.
The schema and canonical constraints are unchanged.
"""
import json
from .producer_v3 import request as previous

EXAMPLE = {'groups': {'g99': {'style': {'alignItems': 'center'}, 'nodes': [
    {'id':'title','parent':'root','kind':'text','role':'example title','text':'Example',
     'style':{'fontSize':12,'lineHeight':16,'color':'#111111'}},
    {'id':'space','parent':'root','kind':'separator','role':'example blank flex spacer','style':{'flex':1}},
    {'id':'action','parent':'root','kind':'button','role':'example action','layout':'row',
     'action':'example_action','disabled':None,'style':{'alignItems':'center'}},
    {'id':'label','parent':'action','kind':'text','role':'example action label','text':'Open',
     'style':{'fontSize':12,'lineHeight':16,'color':'#111111'}}]}}}


def request(model,stage,entry,chunk,images,shallow=None,background=None,repair=None):
    body,bindings=previous(model,stage,entry,chunk,images,shallow,background,repair)
    if stage=='local':
        body['input'][0]['content'].insert(1,{'type':'input_text','text':
            'WIRE SHAPE EXAMPLE ONLY (g99 and the example labels/actions are not source content; '
            'use ONLY the requested group IDs and real screenshot content). All nodes are siblings in '
            'ONE flat array; only parent links encode nesting. A node NEVER contains nodes, children '
            'or nodes_hint. Each object key occurs ONCE. Empty row/column/button is invalid: a true '
            'blank spacing footprint uses separator with the original intended flex/size; do not '
            'remove real controls or invent children. Icon nodes use the required icon string. '
            'Container borders support only the declared typed style fields; do not invent '
            'borderTopWidth/borderTopColor.\n'+json.dumps(EXAMPLE,ensure_ascii=False)})
    return body,bindings
