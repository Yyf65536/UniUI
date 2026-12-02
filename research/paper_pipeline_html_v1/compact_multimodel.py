"""Within-model short-table comparisons with one fixed source and shallow DSL."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import fcntl
from pathlib import Path

from paper_pipeline_v1.clients import LegacyClient, OfficialClient, ScopedClient, verify_release
from paper_pipeline_v1.policy import OFFICIAL, model_policy
from viewport_v4.common import ROOT, read, save, sha
from viewport_v8.probe import system_proxy

from .compact_prompt_probe import CompactClient, PAGE
from .feedback import HtmlEmitter
from .source_prompt_controls import Control
from .source_prompt_pilot import INPUT, one

MODELS = ('gpt-5.6-luna','glm-5.3-flash','deepseek-v4.1-flash','gpt-6.1-terra')
ARMS = ('original_prompt','compact_tracks')
PILOT = ROOT/'outputs/html-paper-v1-source-prompt-dev-20261109'
COMPACT = ROOT/'outputs/html-paper-v1-compact-prompt-dev-20261109'


def run(output, node):
    protocol=read(PILOT/'PROTOCOL.json')
    verify_release(protocol['release_manifest'],protocol['release_sha256'])
    assert all(sha(path)==digest for path,digest in protocol['input_bindings'].items())
    evidence_file=COMPACT/'COMPACT_EVIDENCE.json'
    evidence=read(evidence_file)
    cell=protocol['cells'][PAGE]
    fixed=cell['baseline'][MODELS[0]]
    protocol.update(pages=[PAGE], models=MODELS, arms=ARMS, targets={PAGE:protocol['targets'][PAGE]},
                    cells={PAGE:dict(cell,baseline={m:fixed for m in MODELS})},
                    physical_cap_per_arm=4,total_physical_cap=4*len(MODELS)*len(ARMS),
                    scope='One fixed source, shared shallow DSL and surrounding groups. One paired local generation per model and arm. Same Mobile stage and correction allowance.')
    for f in (Path(__file__).resolve(),evidence_file,Path(__file__).with_name('compact_prompt_probe.py'),
              Path(__file__).with_name('source_prompt_controls.py'),PILOT/'PROTOCOL.json'):
        protocol['input_bindings'][str(f)]=sha(f)
    output.mkdir(exist_ok=False)
    manifest=output/'PROTOCOL.json'
    save(manifest,protocol)
    digest=sha(manifest)
    proxy=system_proxy()
    sources=read(INPUT/'SOURCES.json')

    def execute(model):
        for arm in ARMS:
            root=output/model/arm
            root.mkdir(parents=True)
            with (root/'process.lock').open('a') as lock:
                fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                official=model_policy(model)[0]==OFFICIAL
                provider=(OfficialClient(root,model,4,proxy) if official else LegacyClient(root,model,4))
                client=ScopedClient(provider,lock,manifest,digest,protocol,model,'full')
                try:
                    selected=(Control(client,arm) if arm=='original_prompt' else CompactClient(client,evidence))
                    print(model,arm,'started',flush=True)
                    result=one(selected,protocol,sources,model,PAGE,root/f'page-{PAGE}',HtmlEmitter(node))
                    print(model,arm,result['status'],flush=True)
                finally:
                    client.close()
                if result['status']=='provider_stop':
                    break

    with ThreadPoolExecutor(max_workers=len(MODELS)) as pool:
        list(pool.map(execute,MODELS))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    parser.add_argument('node')
    args=parser.parse_args()
    run(args.output.resolve(),args.node)


if __name__=='__main__':
    main()
