"""Merge browser text range fragments that occupy the same visual line."""
from copy import deepcopy


def measure(diagnostics):
    result = deepcopy(diagnostics)
    for fragment in result['dslTextFragments']:
        lines = []
        for box in sorted(fragment['lineBoxes'], key=lambda b: (b[1], b[0])):
            if lines:
                last = lines[-1]
                overlap = min(last[3], box[3]) - max(last[1], box[1])
                same_line = overlap >= .8 * min(last[3]-last[1], box[3]-box[1])
            else:
                same_line = False
            if same_line:
                lines[-1] = [min(last[0], box[0]), min(last[1], box[1]),
                             max(last[2], box[2]), max(last[3], box[3])]
            else:
                lines.append(list(box))
        fragment['lineBoxes'] = lines
    return result
