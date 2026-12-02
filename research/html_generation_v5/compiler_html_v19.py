"""V19 shared inline text runs compiled to native inline HTML spans."""
from html import escape
import re

from viewport_v2.dsl import digest, need
from .rich_text_v19 import compose

ICON_TEXT = {
    'arrow-back': '←', 'chevron-left': '‹', 'arrow-drop-down': '▾',
    'search': '⌕', 'add': '+', 'info-outline': 'ⓘ', 'check': '✓',
    'close': '×', 'person-outline': '♙',
}


def css(style):
    declarations = []
    for key, value in style.items():
        prop = re.sub(r'[A-Z]', lambda match: '-' + match[0].lower(), key)
        if key == 'flex':
            value = f'{value} {1 if value else 0} {"0px" if value else "auto"}'
        elif type(value) in (int, float) and key not in {'flexShrink', 'zIndex'}:
            value = f'{value}px'
        elif key == 'fontFamily' and value == 'system':
            value = 'system-ui'
        declarations.append(f'{prop}:{value}')
    return ';'.join(declarations)


def attrs(**values):
    return ''.join(f' {key.replace("_", "-")}="{escape(str(value), quote=True)}"'
                   for key, value in values.items())


def compile_html(shallow, local, preflight):
    dsl = compose(shallow, local, preflight)
    components = {item['id']: item for item in dsl['components']}
    trace = []

    def emit_node(node, parent, group):
        kind = node['kind']
        ident = node['id']
        style = dict(node.get('style', {}))
        if kind in {'row', 'column', 'button'}:
            style = {'display': 'flex', 'flexDirection': node.get('layout', kind), **style}
        if kind == 'text':
            style = {'flexShrink': 1, 'whiteSpace': 'pre-wrap', **style}
        if kind == 'checkbox':
            style = {'width': 14, 'height': 14, 'borderWidth': 1, 'borderRadius': 7,
                     'borderColor': '#888888', **style}
            if node.get('checked'):
                style.setdefault('backgroundColor', style.get('color', '#444444'))
        trace.append({'id': ident, 'parent': parent, 'group': group, 'kind': kind})
        if kind == 'input' and 'placeholderColor' in node:
            style['--placeholder-color'] = node['placeholderColor']
        attributes = attrs(data_uniui_node=ident, data_uniui_kind=kind, style=css(style))
        if kind in {'input', 'button', 'checkbox'}:
            attributes += attrs(aria_label=node['role'])
            if node.get('disabled'):
                attributes += ' disabled'
        if 'action' in node:
            attributes += attrs(data_uniui_action=node['action'])
        if kind == 'text':
            content = escape(node['text'])
            if 'runs' in node:
                content = ''.join('<span'+attrs(data_uniui_run=i, style=css(run['style']))+'>'+escape(run['text'])+'</span>'
                                  for i, run in enumerate(node['runs']))
            return f'<span{attributes}>{content}</span>' 
        if kind == 'icon':
            return f'<span aria-hidden="true"{attributes}>{ICON_TEXT[node["icon"]]}</span>'
        if kind == 'input':
            inputmode = {'phone-pad': 'tel', 'numeric': 'numeric', 'email-address': 'email'}
            attributes += attrs(type='password' if node.get('secureTextEntry') else 'text',
                                inputmode=inputmode.get(node.get('keyboardType'), 'text'),
                                placeholder=node.get('placeholder', ''), value=node.get('value', ''))
            return f'<input{attributes}>'
        if kind == 'checkbox':
            checked = ' checked' if node.get('checked') else ''
            return f'<input type="checkbox"{attributes}{checked}>'
        if kind == 'separator':
            return f'<div role="separator"{attributes}></div>'
        children = ''.join(emit_node(child, ident, group) for child in node['children'])
        if kind == 'button':
            invalid = {'button', 'input', 'checkbox'}
            need(not any(item['kind'] in invalid for item in descendants(node)),
                 'HTML_NESTED_INTERACTIVE:' + ident)
            return f'<button type="button"{attributes}>{children}</button>'
        return f'<div{attributes}>{children}</div>'

    def emit_frame(node, offset=None):
        x1, y1, x2, y2 = node['box']
        style = {'width': x2 - x1, 'height': y2 - y1}
        if offset is not None:
            style.update(marginLeft=x1 - offset[0], marginTop=y1 - offset[1])
        if node['kind'] == 'group':
            group = components[node['id']]
            tag = attrs(data_uniui_group=group['id'], data_uniui_component=group['component'],
                        aria_label=group['role'], style=css(style))
            return f'<section{tag}>{emit_node(group["root"], None, group["id"])}</section>'
        direction = node['kind']
        style.update(display='flex', flexDirection=direction)
        axis = 0 if direction == 'row' else 1
        cursor = [x1, y1]
        children = []
        for child in node['children']:
            children.append(emit_frame(child, cursor))
            cursor[axis] = child['box'][axis + 2]
        return f'<div style="{css(style)}">{"".join(children)}</div>'

    width, height = dsl['canvas']
    topology = dsl['topology']
    content = emit_frame(topology['flow'], [0, 0])
    for index, layer in enumerate(topology['layers'], 1):
        node = layer['node']
        x, y = node['box'][:2]
        style = css({'position': 'absolute', 'left': x, 'top': y, 'zIndex': index})
        content += f'<div style="{style}">{emit_frame(node)}</div>'

    background = dsl['background']
    style = {'width': width, 'minHeight': height, 'position': 'relative',
             'backgroundColor': background['color']}
    if 'gradient' in background:
        gradient = background['gradient']
        stops = ','.join(f'{color} {location * 100:g}%'
                         for color, location in zip(gradient['colors'], gradient['locations']))
        style['backgroundImage'] = f'linear-gradient(to bottom,{stops})'
    page = f'''<!doctype html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>UniUI</title>
<style>
* {{ box-sizing: border-box; border-style: solid; border-width: 0; flex-shrink: 0; }}
body {{ margin: 0; font-family: system-ui, sans-serif; }}
button, input {{ margin: 0; padding: 0; font: inherit; color: inherit; background: transparent; }}
input::placeholder {{ color: var(--placeholder-color, currentColor); }}
input[type=checkbox] {{ appearance: none; }}
</style></head><body>
<main style="{css(style)}">{content}</main>
</body></html>
'''
    return page, {'dsl_sha256': digest(dsl), 'nodes': trace}, dsl


def descendants(node):
    for child in node.get('children', []):
        yield child
        yield from descendants(child)


def main():
    import argparse
    import json
    from pathlib import Path

    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('shallow', 'local', 'preflight', 'destination'):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    page, proof, dsl = compile_html(*(json.loads(path.read_text(encoding='utf-8'))
                                     for path in (args.shallow, args.local, args.preflight)))
    args.destination.mkdir(parents=True, exist_ok=False)
    (args.destination / 'index.html').write_text(page, encoding='utf-8')
    for name, value in [('compile-proof.json', proof), ('unified-dsl.json', dsl)]:
        (args.destination / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n',
                                             encoding='utf-8')


if __name__ == '__main__':
    main()
