#!/usr/bin/env python3
"""Compile one validated canonical DSL with the frozen RN/Flutter/ArkUI emitters."""
import argparse,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'research'),str(ROOT/'src')]
from mobile_feedback_v17.compiler import compile_rn
from mobile_flutter20_v1.compiler import compile_flutter
from backends.arkts_compiler import compile_arkts
p=argparse.ArgumentParser();p.add_argument('dsl',type=Path);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
d=json.loads(a.dsl.read_text());a.output.mkdir(parents=True,exist_ok=True)
for suffix,compiler in [('tsx',compile_rn),('dart',compile_flutter),('ets',compile_arkts)]:
 code,proof=compiler(d)
 (a.output/('GeneratedScreen.'+suffix)).write_text(code)
 (a.output/('proof-'+suffix+'.json')).write_text(json.dumps(proof,indent=2)+'\n')
 if suffix=='dart':
  (a.output/'main.dart').write_text(code+"\nvoid main() => runApp(const MaterialApp(debugShowCheckedModeBanner:false,home:Scaffold(body:GeneratedScreen())));\n")
print('Compiled RN, Flutter and ArkUI from the same unchanged canonical DSL')
