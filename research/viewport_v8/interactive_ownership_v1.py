"""Locate nested action surfaces before compilation; never rewrite actions.

The frozen evaluator counts every visible Pressable ancestor of a label.
Consequently a nested Pressable makes its label's control ownership ambiguous.
This prospective generation constraint is separate from historical acceptance.
"""
from copy import deepcopy

PRESSABLE_KINDS = frozenset(('button', 'checkbox'))


def diagnose(local):
    pairs, labels = [], []
    for index, group in enumerate(local['locals']):
        def walk(node, path, owners):
            own = owners
            if node['kind'] in PRESSABLE_KINDS:
                target = {'id': node['id'], 'path': path, 'kind': node['kind'],
                          'action': node.get('action', node['id'])}
                if owners:
                    pairs.append({'group': group['group_id'], 'child': deepcopy(target),
                                  'ancestors': deepcopy(owners)})
                own = [*owners, target]
            if node['kind'] == 'text' and len(own) > 1:
                labels.append({'group': group['group_id'], 'node': node['id'], 'path': path,
                    'text': node['text'], 'owners': deepcopy(own)})
            for i, child in enumerate(node.get('children', [])):
                walk(child, path+f'/children/{i}', own)
        walk(group['root'], f'/locals/{index}/root', [])
    return {'nested_surfaces': pairs, 'multiply_owned_labels': labels,
            'exclusive_pressable_ownership': not pairs,
            'no_mutation': True, 'historical_acceptance_changed': False,
            'scope': 'Static ancestry only; visibility, source labels and actual placement require unchanged render/evaluator.'}


def issues(local):
    report = diagnose(local)
    return [{'stage': 'interaction_ownership', 'code': 'NESTED_ACTION_SURFACE',
        'path': row['child']['path'], 'expected':
        'Disjoint action surfaces under noninteractive layout containers; preserve source content and required actions. Do not nest Pressables or invent an encompassing click action.',
        'actual': row, 'node': row['child']['id'], 'group': row['group']}
        for row in report['nested_surfaces']]
