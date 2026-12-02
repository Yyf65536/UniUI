"""Source foreground sample accompanies ink size; no style or font inference."""
import numpy as np
from PIL import Image
from .source_ink import observe as ink_observe, INK_DISTANCE


def add_foreground_sample(image, raster):
    if raster['status'] != 'measured':
        return dict(raster, foreground_color_status='ambiguous_not_sampled')
    pixels = np.asarray(image.crop(tuple(raster['sample_box_xyxy'])).convert('RGB')).astype(np.int16)
    background = np.asarray(raster['perimeter_median_rgb'])
    distances = np.max(np.abs(pixels-background), axis=2)
    selected = distances[distances >= INK_DISTANCE]
    threshold = float(np.quantile(selected, .75))
    sample = pixels[distances >= threshold]
    median = np.median(sample, axis=0)
    return dict(raster, foreground_color_status='source_high_contrast_pixel_sample',
                high_contrast_median_rgb=median.tolist(),
                high_contrast_median_hex='#' + ''.join(f'{round(v):02x}' for v in median),
                high_contrast_pixel_count=len(sample),
                foreground_color_note='Observed source pixels, potentially including icons and antialiasing; not an exact font/style label.')


def observe(entry):
    result = ink_observe(entry)
    with Image.open(entry['receipt']['reference']) as image:
        for group in result.values():
            for row in group:
                row['raster'] = add_foreground_sample(image, row['raster'])
    return result
