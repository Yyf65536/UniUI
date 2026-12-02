"""Source-only, native-pixel component atlas for the two codegen arms.

Detector Compo boxes are observation windows, not glyph ink extents. Keep the
entire window, including whitespace and captions, without resizing or tracing.
Selection uses only frozen source detections/groups; never candidate DSL/score.
"""
from copy import deepcopy
from io import BytesIO
import base64
import hashlib
import json
import math
from pathlib import Path

from PIL import Image, ImageDraw
from .group_checkpoints import digest
from .grouping import area, box_values, contains_center, intersection, sha
from .io_utils import read_json, write_json, write_text

CONTRACT = 'source_native_component_atlas_v1'
PARAMETERS = {'canonical_min_side': 6, 'canonical_max_side': 96,
    'native_max_side': 320, 'maximum_components': 64,
    'columns': 4, 'tiles_per_page': 16, 'margin': 12, 'label_height': 20,
    'cell_sizing': 'per_page_maximum_native_crop'}
POLICY = ('Source Compo observation windows may contain a glyph, whitespace and a '
    'separate caption. The window is NOT a proven glyph box. All crop pixels are '
    'native sRGB, pasted without resizing; atlas labels/grid are metadata, not UI. '
    'No automatic node/ink-box inference, source-raster embedding, trace, score '
    'selection, gate relaxation or additional model retry. Identical atlas facts '
    'and images for candidate art codegen and fresh Direct only; not perception '
    'or repair calls. Extra image-input/CPU cost is not a free DSL-only gain.')


def validate_config(config):
    flag = config.get('source_component_detail_contract')
    if flag not in (None, CONTRACT):
        raise ValueError('UNKNOWN_SOURCE_COMPONENT_DETAIL_CONTRACT')
    if flag and (not config.get('accepted_grouping_dir') or any(config.get(k) != v for k, v in {
        'source_pipeline_revision': 'source_execution_v6', 'grouping_mode': 'grounded_v1',
        'local_structure': 'semantic_leaves_v1', 'local_coordinate_contract': 'declared_source_frame_v1',
        'local_skeleton_schema_contract': 'source_shallow_schema_v1',
        'execution_codegen': 'leaf_scaffold_v1',
    }.items())):
        raise ValueError('COMPONENT_DETAIL_REQUIRES_BOUND_ACCEPTED_DECLARED_SHALLOW')
    return flag


def pixel_digest(image):
    return hashlib.sha256(str(image.size).encode() + image.convert('RGB').tobytes()).hexdigest()


def build(native, canvas, grouping, atoms, bindings):
    """Return a deterministic manifest/images; no model, DSL or output arguments."""
    if (len(canvas) != 2 or any(type(v) not in (int, float) or not math.isfinite(v)
            or v <= 0 for v in canvas) or list(grouping.get('canvas', [])) != list(canvas)):
        raise ValueError('COMPONENT_DETAIL_CANVAS')
    native = native.convert('RGB')
    sx, sy = native.width/canvas[0], native.height/canvas[1]
    if not all(math.isfinite(v) and v > 0 for v in (sx, sy)):
        raise ValueError('COMPONENT_DETAIL_SCALE')
    groups = grouping.get('groups', [])
    group_boxes = []
    seen = set()
    for g in groups:
        b = box_values(g['boundingBox'])
        if (not isinstance(g.get('id'), str) or not g['id'] or g['id'] in seen
                or min(b[:2]) < 0 or b[2] > canvas[0] or b[3] > canvas[1] or area(b) <= 0
                or g.get('layer') not in ('base', 'overlay')):
            raise ValueError('COMPONENT_DETAIL_GROUP')
        seen.add(g['id']); group_boxes.append((g, b))
    selected, omitted, atom_ids = [], [], set()
    for atom in atoms:
        if not isinstance(atom.get('id'), str) or not atom['id'] or atom['id'] in atom_ids:
            raise ValueError('COMPONENT_DETAIL_ATOM_ID')
        atom_ids.add(atom['id'])
        if atom.get('class') != 'Compo':
            continue
        b = atom.get('canvas_box')
        if (not isinstance(b, list) or len(b) != 4 or any(type(v) not in (int, float)
                or not math.isfinite(v) for v in b) or min(b[:2]) < 0
                or b[2] > canvas[0] or b[3] > canvas[1] or area(b) <= 0):
            raise ValueError('COMPONENT_DETAIL_ATOM_BOX')
        reason = None
        sides = (b[2]-b[0], b[3]-b[1])
        if min(sides) < PARAMETERS['canonical_min_side'] or max(sides) > PARAMETERS['canonical_max_side']:
            reason = 'outside_fixed_canonical_detail_range'
        owners = [(g, gb, intersection(gb, b)/area(b)) for g, gb in group_boxes if contains_center(gb, b)]
        owners.sort(key=lambda o: (o[0]['layer'] == 'overlay', o[2], -area(o[1])), reverse=True)
        if not owners or owners[0][2] < .5:
            reason = reason or 'no_majority_source_group'
        elif len(owners) > 1 and (owners[0][0]['layer'], owners[0][2], area(owners[0][1])) == (
                owners[1][0]['layer'], owners[1][2], area(owners[1][1])):
            reason = reason or 'ambiguous_source_group'
        # The declared full-page endpoint is exactly the native endpoint, even
        # when (native_height/canvas_height)*canvas_height rounds upward by one
        # ULP (1920.0000000000002). This is not a box/ink clamp or resize.
        nb = [math.floor(b[0]*sx), math.floor(b[1]*sy),
            native.width if b[2] == canvas[0] else math.ceil(b[2]*sx),
            native.height if b[3] == canvas[1] else math.ceil(b[3]*sy)]
        if min(nb[:2]) < 0 or nb[2] > native.width or nb[3] > native.height:
            raise ValueError('COMPONENT_DETAIL_ROUNDED_CROP_OUTSIDE_NATIVE')
        if max(nb[2]-nb[0], nb[3]-nb[1]) > PARAMETERS['native_max_side']:
            reason = reason or 'native_crop_too_large_no_resizing'
        if len(selected) >= PARAMETERS['maximum_components']:
            reason = reason or 'fixed_source_order_capacity'
        if reason:
            omitted.append({'atom_id': atom['id'], 'reason': reason}); continue
        g, gb, fraction = owners[0]
        crop = native.crop(nb)
        selected.append({'tile_id': f't{len(selected):03d}', 'atom_id': atom['id'],
            'source_id': atom.get('source_id'), 'group_id': g['id'], 'group_page_xyxy': gb,
            'observation_page_xyxy': list(b),
            'observation_group_xyxy': [b[0]-gb[0], b[1]-gb[1], b[2]-gb[0], b[3]-gb[1]],
            'contained_fraction': fraction, 'native_crop_xyxy': nb,
            'rounded_crop_page_xyxy': [nb[0]/sx, nb[1]/sy, nb[2]/sx, nb[3]/sy],
            'crop_size': list(crop.size), 'crop_pixel_sha256': pixel_digest(crop),
            'complete_glyph_extent_proven': False})
    images, pages = [], []
    for start in range(0, len(selected), PARAMETERS['tiles_per_page']):
        chunk = selected[start:start+PARAMETERS['tiles_per_page']]
        # Compact whitespace in the atlas GRID only; never resize/crop away
        # whitespace within a source observation window.
        cell_w = max(t['crop_size'][0] for t in chunk) + 2*PARAMETERS['margin']
        cell_h = max(t['crop_size'][1] for t in chunk) + 2*PARAMETERS['margin'] + PARAMETERS['label_height']
        page_index = len(images); rows = math.ceil(len(chunk)/PARAMETERS['columns'])
        image = Image.new('RGB', (cell_w*PARAMETERS['columns'], cell_h*rows), 'white')
        draw = ImageDraw.Draw(image)
        for j, tile in enumerate(chunk):
            x = (j % PARAMETERS['columns'])*cell_w + PARAMETERS['margin']
            y = (j // PARAMETERS['columns'])*cell_h + PARAMETERS['margin'] + PARAMETERS['label_height']
            w, h = tile['crop_size']
            draw.text((x, y-PARAMETERS['label_height']), tile['tile_id']+' / '+tile['atom_id'], fill='black')
            draw.rectangle((x-1, y-1, x+w, y+h), outline='#b0b0b0')
            image.paste(native.crop(tile['native_crop_xyxy']), (x, y))
            tile.update(atlas_page=page_index, atlas_crop_xyxy=[x, y, x+w, y+h])
        buf = BytesIO(); image.save(buf, format='PNG'); raw = buf.getvalue()
        pages.append({'file': f'atlas-{page_index:02d}.png', 'size': list(image.size),
            'cell_size': [cell_w, cell_h],
            'sha256': hashlib.sha256(raw).hexdigest(), 'pixel_sha256': pixel_digest(image)})
        images.append(image)
    value = {'schema': CONTRACT, 'parameters': deepcopy(PARAMETERS), 'policy': POLICY,
        'canvas': list(canvas), 'native_size': list(native.size),
        'native_pixels_per_canonical_pixel': [sx, sy], 'native_pixel_sha256': pixel_digest(native),
        'source_bindings': deepcopy(bindings), 'grouping_sha256': digest(grouping),
        'source_atoms_sha256': digest(atoms), 'tiles': selected, 'omitted_components': omitted,
        'pages': pages, 'uses_candidate_dsl_output_or_scores': False,
        'automatic_geometry_changes': False, 'crop_resizing': False}
    value['manifest_sha256'] = digest(value)
    return value, images


def instruction(package):
    view = deepcopy(package)
    view.pop('source_bindings')
    return ('SOURCE COMPONENT DETAIL ATLAS — the following images are SOURCE INPUT, not UI output.\n'
        + json.dumps(view, ensure_ascii=False, allow_nan=False, separators=(',', ':'))
        + '\nKeep the actual visible glyph size/position INSIDE its observation window. A Compo window '
        'can include empty space and the caption below: do NOT fill that whole window with a large '
        'icon. Read native pixels using the recorded scale; output remains canonical PAGE/GROUP '
        'pixels, never atlas-grid or native coordinates. Atlas tile IDs, grid frames and labels are '
        'metadata, not interface content. Existing separately owned captions must render exactly once. '
        'Do not import these crops, embed screenshot/raster pixels or trace the source; implement '
        'the visible simple graphic in code. This observation does not prove complete ink extents '
        'or repair the DSL; keep all original schema/geometry/content gates and response format.')


def save(directory, package, images):
    """Write a fresh codegen input bundle, or verify exact same-call reuse."""
    directory = Path(directory)
    if directory.exists():
        verify(directory, package, images)
        return
    directory.mkdir(parents=True, exist_ok=False)
    for page, image in zip(package['pages'], images):
        image.save(directory/page['file'], format='PNG')
    write_json(directory/'manifest.json', package)
    write_text(directory/'instructions.txt', instruction(package))
    verify(directory, package, images)


def verify(directory, package, images):
    directory = Path(directory)
    if (read_json(directory/'manifest.json') != package
            or (directory/'instructions.txt').read_text() != instruction(package)
            or len(package['pages']) != len(images)):
        raise ValueError('COMPONENT_DETAIL_MANIFEST_OR_PROMPT_DRIFT')
    for page, image in zip(package['pages'], images):
        path = directory/page['file']
        with Image.open(path) as stored:
            if (sha(path) != page['sha256'] or stored.size != image.size
                    or stored.convert('RGB').tobytes() != image.tobytes()):
                raise ValueError('COMPONENT_DETAIL_ATLAS_PIXEL_DRIFT')


def append_message(messages, directory, package):
    value = deepcopy(messages)
    value[0]['content'].append({'text': instruction(package)})
    for page in package['pages']:
        # Hash the very bytes we embed, not a separate earlier filesystem read.
        raw = (Path(directory)/page['file']).read_bytes()
        if hashlib.sha256(raw).hexdigest() != page['sha256']:
            raise ValueError('COMPONENT_DETAIL_MESSAGE_IMAGE_DRIFT')
        value[0]['content'].append({'image': 'data:image/png;base64,'+base64.b64encode(raw).decode('ascii')})
    return value
