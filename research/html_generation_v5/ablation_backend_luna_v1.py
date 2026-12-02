"""Same frozen nested-backend experiment, official Luna portion while funding blocks others."""
from pathlib import Path
import argparse
from viewport_v4.common import ROOT,read,save,sha
from . import ablation_backend_v1 as backend

def configure():
    backend.OUT=ROOT/'outputs/html20-ablation-backend-luna-v1-20261110'
    backend.MODELS=['gpt-5.6-luna']

def main(operation,pages):
    configure()
    if operation=='prepare':
        backend.prepare()
        file=backend.OUT/'PROTOCOL.json';p=read(file)
        p['input_bindings'][str(Path(__file__).resolve())]=sha(Path(__file__).resolve())
        p['execution_partition']='Official Luna portion only while independent third-party account is unfunded. Same nested-backend method and predeclared pilot; other models must be completed separately without resampling Luna.'
        save(file,p)
    else:
        backend.run(pages or read(backend.OUT/'PROTOCOL.json')['pages'])

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('operation',choices=['prepare','run']);a.add_argument('--pages',nargs='+');v=a.parse_args();main(v.operation,v.pages)
