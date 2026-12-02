"""Symmetric32K GLM wire ceiling; retain the original scoped provider adapter."""
from pathlib import Path
from paper_pipeline_v1.legacy_client import LegacyClient
from viewport_v4.common import read, save


class ExtendedGLM(LegacyClient):
    def __init__(self, root, model, cap=2):
        assert model == 'glm-5.3-flash'
        super().__init__(root, model, cap)
        self.raw.max_output_tokens = 32768

    def event(self, record):
        if record['event'] == 'started':
            path = Path(record['request_file'])
            body = read(path)
            body['canonical_budget_field'] = body['max_output_tokens']
            body['max_output_tokens'] = 32768
            body['wire_parameter'] = 'max_tokens'
            save(path, body)
        return super().event(dict(record, wire_max_tokens=32768))
