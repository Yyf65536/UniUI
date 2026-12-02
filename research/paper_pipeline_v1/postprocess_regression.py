"""Replay deterministic transforms against exact, previously rendered DSL captures.

This is a capture-backed unit regression, not a fresh render or quality test.
Every reused capture requires exact DSL and compiled source identity.
"""
import hashlib
import json
import shutil
import sys
from pathlib import Path
from viewport_v4.common import ROOT,read,save,sha
from .pipeline import postprocess,compile_checked

O=ROOT/'outputs/viewport-v8-repair-ablation-20261105'


def key(shallow,local):
    return hashlib.sha256(json.dumps([shallow,local],sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def run(destination):
    destination=Path(destination);destination.mkdir(parents=True,exist_ok=False)
    sources=read(O/'fixed20-within-model-study-18-inputbinding1/SOURCES.json')
    suites=[O/'paper-feedback-v6-within-model54',O/'terra-fixed20-within-model58-http503-recovery1',
            O/'model-extension59-20261107/gpt-5.6-luna',O/'model-extension59-20261107/gpt-6.1-terra']
    records=[];bindings={}
    for suite in suites:
        manifest=read(suite/'CLOSURE_HASHES.json');manifest=manifest.get('bindings',manifest)
        assert all(sha(p)==h for p,h in manifest.items())
        # The GLM/DeepSeek closure binds earlier frozen protocols containing
        # intermediate captures. Include only those explicit artifact paths.
        paths=set(manifest)
        table=suite/('ALL_200_CELLS.json' if suite.name=='paper-feedback-v6-within-model54' else 'ALL_100_CELLS.json')
        rows=read(table)
        paths.update(str(Path(r['render_folder'])/'local.json') for r in rows if r.get('render_folder'))
        if suite.name=='paper-feedback-v6-within-model54':
            for name in ['offline-feedback32','offline-feedback33-deepseek','offline-feedback28']:
                for p in (O/name).rglob('local.json'):paths.add(str(p))
        index={}
        for name in sorted(paths):
            path=Path(name)
            if path.name!='local.json':continue
            folder=path.parent
            if not all((folder/f).exists() for f in ['shallow.json','GeneratedScreen.tsx','render/GeneratedScreen.json','STRONG_GATE.json']):continue
            k=key(read(folder/'shallow.json'),read(path))
            index.setdefault(k,[]).append(folder)
        cells={(r['model'],r['page'],r['arm']):r for r in rows}
        for (model,page,arm),row in cells.items():
            if arm!='raw':continue
            if not row.get('render_folder'):
                records.append(dict(model=model,page=page,status='historical_generation_unavailable',arms=0));continue
            source=Path(row['render_folder']);entry=sources[page];reused=[]
            def emit(folder,shallow,local,current):
                unified,code,proof=compile_checked(shallow,local,current)
                matches=index.get(key(shallow,local),[])
                matches=[p for p in matches if (p/'GeneratedScreen.tsx').read_text()==code]
                assert matches,'NO_EXACT_CAPTURE_FOR_PROPOSED_DSL:'+model+':'+page+':'+str(folder)
                # Byte-equivalent code/DSL; choose lexicographic first, never scores.
                old=matches[0];folder=Path(folder);folder.mkdir(parents=True)
                for f in ['shallow.json','local.json','GeneratedScreen.tsx','STRONG_GATE.json']:
                    shutil.copyfile(old/f,folder/f);bindings[str(old/f)]=sha(old/f)
                (folder/'render').mkdir()
                shutil.copyfile(old/'render/GeneratedScreen.json',folder/'render/GeneratedScreen.json')
                bindings[str(old/'render/GeneratedScreen.json')]=sha(old/'render/GeneratedScreen.json')
                save(folder/'CAPTURE_REUSE.json',dict(source=str(old),exact_DSL_and_code=True,new_render=False))
                reused.append(str(old));return folder
            output=postprocess(source,destination/model/('page-'+page),entry,emit=emit)
            for a,folder in output.items():
                expected=Path(cells[model,page,a]['render_folder'])
                assert read(folder/'local.json')==read(expected/'local.json'),('POSTPROCESS_LOCAL_DRIFT',model,page,a)
                assert read(folder/'shallow.json')==read(expected/'shallow.json'),('POSTPROCESS_SHALLOW_DRIFT',model,page,a)
                assert (folder/'GeneratedScreen.tsx').read_text()==(expected/'GeneratedScreen.tsx').read_text()
            records.append(dict(model=model,page=page,status='four_arms_exact_DSL_code_parity',arms=4,
                                reused_captures=reused,new_render=False))
            print(model,page,'four arms identical',flush=True)
        assert all(sha(p)==h for p,h in manifest.items())
    save(destination/'RESULT.json',dict(rows=records,bindings=bindings,new_api_calls=0,new_renders=0,
        scope='Exact saved-capture deterministic regression only; no new quality or model-success claim.'))


if __name__=='__main__':run(sys.argv[1])
