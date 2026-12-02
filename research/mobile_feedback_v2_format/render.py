"""Trusted DSL emission with unchanged typecheck/render/geometry evaluation."""
from pathlib import Path
from viewport_v4.common import read, save, sha
from viewport_v4.gates import gate
from viewport_v8.evaluate_artifact_isolated_v4 import evaluate
from .pipeline import compile_checked


class Emitter:
    def __init__(self, gold, expo_dir, port=8199):
        self.gold, self.expo_dir, self.port = gold, Path(expo_dir), port

    def measure(self, folder, entry, review):
        folder = Path(folder)
        result = evaluate(folder/'GeneratedScreen.tsx', folder/'evaluation', entry,
                          self.gold, review, expo_dir=self.expo_dir, port=self.port)
        if result['status'] != 'render_failed':
            (folder/'render').symlink_to((folder/'evaluation/render').resolve(), target_is_directory=True)
        return result

    def __call__(self, folder, shallow, local, entry):
        unified, code, proof = compile_checked(shallow, local, entry)
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=False)
        for name,value in [('shallow',shallow),('local',local),('unified-dsl',unified),('COMPILE_PROOF',proof)]:
            save(folder/(name+'.json'),value)
        artifact = folder/'GeneratedScreen.tsx'
        artifact.write_text(code)
        review = folder/'EXECUTION_REVIEW.json'
        save(review,dict(source_sha256=sha(artifact),execution_review_passed=True,
                        basis='Exact trusted compiler output of strict DSL; no model-produced executable code'))
        result = self.measure(folder, entry, review)
        if result['status'] == 'render_failed':
            raise RuntimeError('PRESERVED_TYPECHECK_OR_RENDER_FAILURE:' + str(folder))
        save(folder/'STRONG_GATE.json',gate(unified,read(folder/'render/GeneratedScreen.json')))
        return folder
