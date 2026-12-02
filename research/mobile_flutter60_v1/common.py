from pathlib import Path
import json,os
from mobile_flutter20_v1.runtime import ROOT,read,save,sha
from datetime import datetime,timezone
def now():return datetime.now(timezone.utc).isoformat()
N=ROOT/'outputs/mobile-flutter60-v1-20261121'
PILOT=ROOT/'outputs/mobile-flutter-feedback20-v1-20261121'
CANVAS=ROOT/'outputs/mobile-flutter-canvas-v2-20261121'
DATA=ROOT/'outputs/mobile228-feedback-v17-continuation-1-20261117'
DESIGN=ROOT/'outputs/mobile-transfer60-design-20261118'
UP=ROOT/'external/DeclarUI'
SOURCES=N/'SOURCES.json'
PAGES=[r['page'] for r in read(DESIGN/'CANDIDATE60.json')['rows']]
MODEL='deepseek-v4.1-flash'
H=N/'baseline-harness'
PY=ROOT/'.local/perceptual-metrics-venv/bin/python'
PY_API=Path('$HOME/Library/Application Support/UniUI/metric-venv/bin/python')
PYTHONPATH='research:src:.local/viewport-v3-deps'
PYTHONPATH_PERCEPTION='research:.local/declarui-deps:external/DeclarUI/Scripts/data_preprocess/component_extraction/GroundingDINO-main:external/DeclarUI/Scripts/data_preprocess/component_extraction/lang-segment-anything'
PY_PERCEPTION=PY
