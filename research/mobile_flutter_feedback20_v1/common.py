from pathlib import Path
import json,os
from mobile_flutter20_v1.runtime import read,save,sha,ROOT
from viewport_v4.common import now
N=ROOT/'outputs/mobile-flutter-feedback20-v1-20261121'
PRIOR=ROOT/'outputs/mobile-flutter20-v1-20261118'
DECL=ROOT/'outputs/mobile-declarui-flutter20-v1-20261120'
H=N/'harness'
PAGES=list(map(str,range(1,21)))
MODEL='deepseek-v4.1-flash'
