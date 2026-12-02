"""Explicit within-call allocation planning; original hierarchy remains executable."""
import argparse
from copy import deepcopy
import json
from pathlib import Path

from jsonschema import Draft202012Validator
from viewport_v4.common import read, save, sha
from . import generation_v2 as base


PLAN_GUIDE = '''Before writing groups, emit layout_plan with your numeric allocation decisions for every group. This is part of the same response and token budget. Then implement those decisions in the groups payload.
For each functional region (a header, card, paragraph column, repeated row or button), record its local [x,y,width,height], layout, child track widths, gaps, and typography choices. Use the observed repeated_track heights and header/body boundaries when present: do not replace a 46px card with the natural height of two 14px text lines. Repeated cards must preserve both their internal section heights and the source intervals. Explicitly put the source fills on the relevant nested containers.
Resolve each horizontal width equation before writing the children. Set the usable width of nested rows explicitly when they span their parent; space-between on a content-sized row cannot put an item at the opposite edge. Use a spanning title above the columns, not as a sibling column. For repeated grids calculate card widths plus all gaps and outer padding. Preserve the source column boundaries even if a paragraph is shorter.
Choose initial font sizes using the supplied HTML measurements and source glyph heights. Keep matching text roles consistent; for body text prefer estimates supported by multiple long lines over noisy short labels. Set the corresponding lineHeight, then account for all lines when allocating the region height. Include the chosen values in the emitted styles. Do not rely on a later repair to correct them.
The response schema below extends the payload with layout_plan; return that key FIRST and groups SECOND. The renderer uses the original groups payload. The plan is retained separately as auditable generation reasoning, never converted to code or used to overwrite the generated styles.
'''


def obj(props):
    return dict(type='object', properties=props, required=list(props), additionalProperties=False)


def plan_schema(ids):
    number = dict(type='number')
    positive = dict(type='number', exclusiveMinimum=0)
    typography = obj(dict(role=dict(type='string'), family=dict(type='string'),
                          size=positive, weight=dict(type='string'), line_height=positive))
    region = obj(dict(role=dict(type='string'), local_xywh=dict(type='array', items=number, minItems=4, maxItems=4),
                      layout=dict(type='string', enum=['row', 'column', 'leaf']),
                      child_widths=dict(type='array', items=positive),
                      gap=dict(type='number', minimum=0),
                      typography=dict(type='array', items=typography)))
    return obj({gid: dict(type='array', items=region, minItems=1) for gid in ids})


class PlanTransport:
    def __init__(self, client):
        self.client = client

    def call(self, tag, body, images):
        body = deepcopy(body)
        schema = body['text']['format']['schema']
        plans = plan_schema(schema['properties']['groups']['required'])
        schema['properties'] = dict(layout_plan=plans, **schema['properties'])
        schema['required'] = ['layout_plan'] + schema['required']
        body['input'][0]['content'].append(dict(type='input_text', text=PLAN_GUIDE))
        text, response = self.client.call(tag, body, images)
        folder = self.client.client.root
        (folder/(tag+'.with-plan.txt')).write_text(text)
        try:
            value = json.loads(text)
        except ValueError:
            return text, response
        if not isinstance(value, dict):
            return text, response
        plan = value.pop('layout_plan', None)
        errors = [e.message for e in Draft202012Validator(plans).iter_errors(plan)]
        save(folder/(tag+'.PLAN.json'), dict(plan=plan, valid=not errors, errors=errors,
             role='Within-call generation reasoning only. No plan-to-style rewriting.',
             payload_unchanged=True))
        return json.dumps(value, ensure_ascii=False), response


class PlanningClient(base.PlanningClient):
    def __init__(self, client, case, slots):
        super().__init__(PlanTransport(client), case, slots)


def run(evidence, output, node, pages, models):
    base.prepare(evidence, output, models)
    protocol = read(output/'PROTOCOL.json')
    assert set(pages) <= set(protocol['pages'])
    protocol['pages'] = pages
    protocol['physical_cap_per_page'] = {p: protocol['physical_cap_per_page'][p] for p in pages}
    protocol['input_bindings'][str(Path(__file__).resolve())] = sha(__file__)
    protocol['generation_revision'] = 'Same-call explicit allocation plan before groups, supplied to both arms. Same canonical hierarchy, renderers and physical caps. Plans retained but no generated styles rewritten from them.'
    save(output/'PROTOCOL.json', protocol)
    base.PlanningClient = PlanningClient
    base.run(output, node)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('evidence', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('node')
    parser.add_argument('--pages', nargs='+', default=['360', '1215', '1492'])
    parser.add_argument('--models', nargs='+', default=['gpt-5.6-luna'])
    args = parser.parse_args()
    run(args.evidence.resolve(), args.output.resolve(), args.node, args.pages, args.models)
