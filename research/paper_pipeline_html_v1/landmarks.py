"""Lower explicitly identified source regions to semantic HTML landmarks.

This pass only changes the compiler-owned group wrappers. It uses the source
group description, never reference DOM tags or image metrics.
"""
import re

SECTION = re.compile(r'<section(?P<attributes> data-uniui-group="(?P<id>[^"]+)"[^>]*)>(?P<body>.*?)</section>',
                     re.DOTALL)


def group_tags(dsl):
    tags = {}
    for group in dsl['components']:
        name = group['name'].casefold()
        tag = 'section'
        if re.search(r'\bfooter\b', name):
            tag = 'footer'
        elif re.search(r'\bsidebar\b', name):
            tag = 'nav' if re.search(r'\bnavigation\b', name) else 'aside'
        elif re.match(r'^(global header|top navigation|site header|brand header)\b', name):
            tag = 'header'
        elif re.match(r'^breadcrumb\b', name):
            tag = 'nav'
        elif re.search(r'\barticle\b', name) and re.match(r'^content display\b', name):
            tag = 'article'
        elif re.match(r'^main content\b', name):
            tag = 'main'
        tags[group['id']] = tag
    if list(tags.values()).count('main') > 1:
        tags = {ident: ('section' if tag == 'main' else tag) for ident, tag in tags.items()}
    return tags


def lower_landmarks(html, dsl):
    tags = group_tags(dsl)
    seen = set()

    def replace(match):
        ident = match['id']
        if ident in seen:
            raise ValueError('DUPLICATE_HTML_GROUP:' + ident)
        seen.add(ident)
        tag = tags[ident]
        return f'<{tag}{match["attributes"]}>{match["body"]}</{tag}>'

    # The outer canvas is structural. Keep site-wide headers and footers
    # outside the main landmark when source evidence identifies them.
    if any(tag in {'main', 'header', 'footer'} for tag in tags.values()):
        if html.count('<main style=') != 1 or html.count('</main>') != 1:
            raise ValueError('EXPECTED_COMPILER_CANVAS')
        html = html.replace('<main style=', '<div style=', 1).replace('</main>', '</div>', 1)
    rendered = SECTION.sub(replace, html)
    if seen != tags.keys():
        raise ValueError('HTML_GROUP_MAPPING_INCOMPLETE')
    return rendered, tags
