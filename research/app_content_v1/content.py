"""Source-bound crop preparation. No model output may define the viewport."""
import hashlib
import json
from pathlib import Path
from PIL import Image


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n')


def validate_binding(binding, size, digest):
    if binding['source_sha256'] != digest or binding['native_size'] != list(size):
        raise ValueError('CROP_SOURCE_BINDING')
    if binding.get('review_status') != 'approved_source_only':
        raise ValueError('CROP_REQUIRES_SOURCE_REVIEW')
    if binding.get('app_content_intersects_exclusion') is not False:
        raise ValueError('CROP_WOULD_REMOVE_APP_CONTENT')
    b = binding['content_box_xyxy']
    if (len(b) != 4 or any(type(x) is not int for x in b)
            or not (0 <= b[0] < b[2] <= size[0] and 0 <= b[1] < b[3] <= size[1])):
        raise ValueError('CROP_BOUNDS')
    if b[0] != 0 or b[2] != size[0]:
        raise ValueError('SIDE_CROPPING_NOT_AUTHORIZED')
    return tuple(b)


def prepare(binding, destination, width=375):
    from uniui.fullpage_metrics import load_srgb
    from uniui.canvas import Canvas
    dest = Path(destination)
    if dest.exists():
        raise ValueError('OUTPUT_EXISTS')
    source = Path(binding['source'])
    im, color = load_srgb(source, assume_untagged_srgb=True)
    box = validate_binding(binding, im.size, sha(source))
    dest.mkdir(parents=True)
    native = dest / 'native-content.png'
    im.crop(box).save(native)
    canvas = Canvas.from_image(native, width)
    canonical = dest / 'reference.png'
    canvas.prepare_image(native, canonical)
    receipt = dict(binding, native_content=str(native), native_content_sha256=sha(native),
                   reference=str(canonical), reference_sha256=sha(canonical),
                   native_content_size=[box[2]-box[0], box[3]-box[1]], canvas=list(canvas.size),
                   transform={'translation':[-box[0],-box[1]],
                              'scale_xy':[canvas.width/(box[2]-box[0]), canvas.height/(box[3]-box[1])]},
                   original_color_policy=color, generated_output_used=False)
    save(dest / 'CROP_RECEIPT.json', receipt)
    return receipt


def map_box(box, receipt):
    """Map original xyxy once, rejecting clipped application annotations."""
    l,t,r,b = receipt['content_box_xyxy']
    if not (l <= box[0] < box[2] <= r and t <= box[1] < box[3] <= b):
        raise ValueError('ANNOTATION_INTERSECTS_EXCLUDED_REGION')
    sx,sy=receipt['transform']['scale_xy']
    return [(box[0]-l)*sx,(box[1]-t)*sy,(box[2]-l)*sx,(box[3]-t)*sy]
