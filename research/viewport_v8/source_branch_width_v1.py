"""Expand a source-bound text column into its following layout margin.

The following fixed artwork stays at the same horizontal coordinate: added
column width is subtracted from its marginLeft. No font, text, artwork size,
source frame or acceptance threshold is changed. A fresh render is mandatory.
"""
from copy import deepcopy
import math


def allocate(local, capture, observations):
    out = deepcopy(local)
    geo = {}
    for item in capture['diagnostics']['dslGeometry']:
        geo.setdefault(item['id'], []).append(item)
    obs = {}
    for item in observations:
        obs.setdefault(item['node'], []).append(item)
    changes, solutions, skips = [], [], []
    number = lambda x: type(x) in (int, float) and math.isfinite(x) and x >= 0
    def walk(n):
        return [n] + [v for c in n.get('children', []) for v in walk(c)]
    def axis(n):
        return n.get('layout') if n['kind'] == 'button' else n['kind']
    for group in out['locals']:
        for row in walk(group['root']):
            children = row.get('children', [])
            rs = row.get('style', {})
            if (axis(row) != 'row' or len(children) != 2
                or rs.get('flexWrap', 'nowrap') != 'nowrap'
                or rs.get('justifyContent', 'flex-start') != 'flex-start'
                or not number(rs.get('gap', 0))):
                continue
            branch, artwork = children
            bs, ars = branch.get('style', {}), artwork.get('style', {})
            if (branch['kind'] != 'column' or artwork['kind'] not in ('separator', 'image')
                or artwork.get('children') or not number(bs.get('width')) or bs['width'] <= 0
                or not number(ars.get('width')) or not number(ars.get('height'))
                or not number(ars.get('marginLeft')) or ars['marginLeft'] <= 0):
                continue
            if any(k in s for s in (bs, ars) for k in ('flex', 'flexGrow', 'flexShrink', 'flexBasis', 'minWidth', 'maxWidth')):
                continue
            if any(bs.get(k, 0) for k in ('padding', 'paddingLeft', 'paddingRight', 'borderWidth')):
                continue
            if len(geo.get(branch['id'], [])) != 1 or len(geo.get(artwork['id'], [])) != 1:
                continue
            bb, ab = geo[branch['id']][0]['box'], geo[artwork['id']][0]['box']
            if abs(bb[2] - bb[0] - bs['width']) > 1/64 or abs(ab[2] - ab[0] - ars['width']) > 1/64:
                continue
            targets = []
            invalid = False
            # Only direct text leaves have a proven width dependency here.
            for child in branch.get('children', []):
                if child['kind'] != 'text' or len(obs.get(child['id'], [])) != 1:
                    continue
                o = obs[child['id']][0]
                if not (o.get('extra_lines', 0) or 0) > 0:
                    continue
                cs = child.get('style', {})
                if (o.get('accepted_style') != cs or not o.get('source_text_exact')
                    or o.get('source_lines') != 1 or o.get('render_lines', 0) <= 1
                    or any(k in cs for k in ('width', 'minWidth', 'maxWidth', 'flex', 'flexGrow', 'flexShrink', 'flexBasis'))
                    or any(cs.get(k, 0) for k in ('padding', 'paddingLeft', 'paddingRight', 'borderWidth', 'marginLeft', 'marginRight'))
                    or abs(o['content_width'] - bs['width']) > 1/64):
                    invalid = True; break
                src = [s for s in o['line_advances'] if s['kind'] == 'source']
                authored = [s for s in o['line_advances'] if s['kind'] == 'authored']
                if (len(src) != 1 or len(authored) != 1
                    or not number(src[0]['advance']) or src[0]['advance'] != authored[0]['advance']
                    or src[0]['text'] != authored[0]['text']):
                    invalid = True; break
                source = src[0]['source_box']; advance = src[0]['advance']
                if abs(advance - (source[2] - source[0])) / 2 > 12:
                    invalid = True; break
                if advance > bs['width']:
                    targets.append({'node': child['id'], 'source_box': source,
                                    'advance': advance, 'old_lines': o['render_lines']})
            if invalid or not targets:
                continue
            width = math.ceil(max(t['advance'] for t in targets) * 64) / 64
            delta = width - bs['width']
            margin = ars['marginLeft'] - delta
            if margin < 0:
                skips.append({'row': row['id'], 'reason': 'following margin insufficient', 'needed': delta,
                              'available_margin': ars['marginLeft']}); continue
            # Width and margin sum is invariant. Positive blank space is not
            # used to shift the artwork or change any source ownership frame.
            for n, field, value in ((branch, 'width', width), (artwork, 'marginLeft', margin)):
                s = n['style']
                changes.append({'group': group['group_id'], 'node': n['id'], 'field': field,
                                'before_present': True, 'before': s[field], 'after': value})
                s[field] = value
            solutions.append({'group': group['group_id'], 'row': row['id'], 'branch': branch['id'],
                'artwork': artwork['id'], 'width_delta': delta, 'targets': targets,
                'old_branch_box': bb, 'old_artwork_box': ab,
                'width_plus_following_margin_unchanged': True, 'fresh_render_required': True})
    nodes = {n['id']: n for g in out['locals'] for n in walk(g['root'])}
    restored = deepcopy(out)
    restore_nodes = {n['id']: n for g in restored['locals'] for n in walk(g['root'])}
    assert len(nodes) == len(restore_nodes)
    for change in reversed(changes):
        s = restore_nodes[change['node']]['style']
        assert s[change['field']] == change['after']
        s[change['field']] = change['before']
    assert restored == local
    return out, {'changes': changes, 'solutions': solutions, 'skips': skips, 'exact_undo_pass': True,
                 'content_fonts_actions_artwork_dimensions_unchanged': True,
                 'acceptance_unchanged': True, 'new_api_calls': 0,
                 'source_xy_acceptance': None, 'not_in_frozen_study': True}
