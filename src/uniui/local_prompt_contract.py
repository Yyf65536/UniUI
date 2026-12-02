"""Unambiguous crop-local output contract; does not change DSL validation."""
from copy import deepcopy


OFFSET_LINE='- `offset`: two-number array `[left, top]`, measured from the parent content area\'s top-left corner.'
FRAME_PARAGRAPH="For this opt-in GROUP-frame output protocol, override only the DSL specification's parent-relative offset convention:"


def local_prompt(prompts, spec, parent, evidence, canvas, coordinate_frame, structure='nested'):
    from .io_utils import stringify_json
    from .local_structure import STRUCTURES,leaf_spec
    if structure not in STRUCTURES:raise ValueError('UNKNOWN_LOCAL_STRUCTURE')
    leaves=structure=='semantic_leaves_v1'
    if leaves and coordinate_frame!='group_v2':raise ValueError('LOCAL_LEAVES_REQUIRE_GROUP_FRAME')
    if coordinate_frame not in ('group_v2','immediate_parent'):
        raise ValueError('UNKNOWN_LOCAL_COORDINATE_FRAME')
    if spec.count(OFFSET_LINE)!=1:
        raise ValueError('LOCAL_SPEC_OFFSET_CONTRACT_CHANGED')
    group_frame=coordinate_frame=='group_v2'
    if group_frame:
        spec=spec.replace(OFFSET_LINE,
            '- `offset`: two-number array `[left, top]`, measured from THIS GROUP crop origin at EVERY nesting level. The program converts this to nested local coordinates after parsing.')
    displayed=deepcopy(parent)
    displayed['style']['offset']=[0,0]
    template='dsl_synthesis/grounded_group_frame.md' if group_frame else 'dsl_synthesis/grounded_local.md'
    if leaves:
        spec=leaf_spec(spec)
        template='dsl_synthesis/grounded_semantic_leaves.md'
    prompt=prompts.render(template,dsl_spec=spec,parent_dsl=stringify_json(displayed),
                          atomic_components=stringify_json(evidence))
    if group_frame and not leaves:
        if prompt.count(FRAME_PARAGRAPH)!=1:
            raise ValueError('LOCAL_GROUP_FRAME_TEMPLATE_CHANGED')
        prompt=prompt.replace(FRAME_PARAGRAPH,'For this GROUP-frame output protocol:')
    width,height=parent['style']['width'],parent['style']['height']
    prompt+=(f'\n\nLOCAL OUTPUT CONTRACT consistent_v1: the full reference canvas is {canvas.width}x{canvas.height} pixels, '
        f'but this call produces ONLY the children inside the {width}x{height} canonical GROUP crop. '
        'The displayed parent above has crop-local offset [0,0]; its page placement is managed by the program. '
        'Do not output a screen/root node, change this enclosing group, rescale detector geometry, or use full-page coordinates. '
        'Detector group_relative_box uses canonical group units. canvas_box is page context only. '
        'A separately labelled NATIVE-DETAIL crop may have more pixels; it is for reading content, not another coordinate canvas. '
        'A partially visible item should describe only its visible content within this group, not invent off-crop content. ')
    prompt+=('All entries are direct leaves using the SAME GROUP origin; there are no grandchildren in this protocol.' if leaves else
             'Every node offset, including grandchildren, uses the SAME GROUP origin; the program performs conversion exactly once.'
             if group_frame else 'Nested offsets use the IMMEDIATE PARENT origin. Convert group-relative detector boxes once, subtracting all ancestor offsets.')
    return prompt
