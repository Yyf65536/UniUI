from pathlib import Path
from viewport_v4.common import ROOT,read,save,sha
OUT=ROOT/'outputs/html484-deepseek-v1-20261111'
OLD=ROOT/'outputs/html50-deepseek-v2-20261111'
DATA=ROOT.parent/'web_datasets'
MODEL='deepseek-v4.1-flash'
NODE='/Applications/ChatGPT.app/Contents/Resources/cua_node/bin/node'
PYTHON=ROOT/'.local/element-eval-venv/bin/python'
METRIC_PYTHON=ROOT/'.local/perceptual-metrics-venv/bin/python'


def save_once(path,value):
    path=Path(path)
    if path.exists():assert read(path)==value,('FROZEN_FILE_DRIFT',str(path))
    else:save(path,value)

