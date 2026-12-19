"""One place that knows where things are. Start scripts with run.py so they always run from the project folder."""
import os
import sys

SRC = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(SRC)

for _d in ('ocr/core', 'ocr/evaluate', 'ocr/experiments', 'ocr/reports', 'ocr/app', 'segmentation', 'scanning'):
    _p = os.path.join(SRC, *_d.split('/'))
    if os.path.isdir(_p) and _p not in sys.path:
        sys.path.append(_p)
