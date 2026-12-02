"""Pinned fourteen-metric implementation, including preserved invalid-OCR nulls."""
from viewport_v8.measure_available_v3 import run

if __name__ == '__main__':
    import sys
    run(*sys.argv[1:])
