"""Explicitly scoped clients, never constructed by offline release verification.

A separately bound cohort/run manifest is required; a method release is not
authorization for a new paid experiment. Credentials are loaded by their own
provider adapters only, and endpoint routing cannot be configured by a prompt.
"""
from pathlib import Path
from copy import deepcopy
import fcntl
from viewport_v4.common import read, save, sha
from viewport_v8.official_model_client59 import Client as BaseOfficial, load_key, StopRun, TerminalBatch
from .legacy_client import LegacyClient
from .policy import model_policy, OFFICIAL, validate_output_tokens, default_output_tokens, check_body
from .requests import official_body


def verify_release(path, expected_sha):
    path = Path(path)
    if sha(path) != expected_sha:
        raise StopRun('RELEASE_MANIFEST_CHANGED')
    for file, digest in read(path)['bindings'].items():
        if sha(file) != digest:
            raise StopRun('RELEASE_BOUND_FILE_CHANGED:' + file)


class OfficialClient(BaseOfficial):
    def __init__(self, root, model, cap, proxy):
        import httpx2
        from openai import OpenAI
        if model_policy(model)[0] != OFFICIAL:
            raise StopRun('OFFICIAL_MODEL_REQUIRED')
        self.root, self.expected_model, self.cap = Path(root), model, cap
        self.key = load_key()
        self.api = OpenAI(api_key=self.key, base_url=OFFICIAL, max_retries=0,
            http_client=httpx2.Client(proxy=proxy, trust_env=False, follow_redirects=False,
                verify=True, timeout=httpx2.Timeout(300, connect=30)))

    def call(self, name, body, images):
        try:
            return super().call(name, official_body(body), images)
        except TerminalBatch as exc:
            events = [e for e in self.events() if e['stage'] == name and e['event'] == 'completed']
            raw = read(events[-1]['response_file']) if events else {}
            if raw.get('status') == 'incomplete' and (raw.get('incomplete_details') or {}).get('reason') == 'max_output_tokens':
                save(self.root/('LENGTH_TERMINAL-'+name+'.json'), dict(stage=name,
                     response_file=events[-1]['response_file'], usage=raw.get('usage'), no_retry=True))
                raise TerminalBatch('LENGTH_TERMINAL_NO_RETRY') from None
            save(self.root/'STOP.json', dict(stage=name, error=str(exc), reason='unexpected_response_terminal'))
            raise StopRun('UNEXPECTED_RESPONSE_TERMINAL') from None


def open_client(run_manifest, expected_sha, model, arm):
    """Call only under the run's exclusive lock and explicit experiment scope."""
    path = Path(run_manifest)
    if sha(path) != expected_sha:
        raise StopRun('RUN_MANIFEST_CHANGED')
    p = read(path)
    if p.get('status') != 'authorized_prepared' or not p.get('authorization_reference'):
        raise StopRun('EXPLICIT_RUN_SCOPE_REQUIRED')
    if model not in p['models'] or arm not in ('full', 'direct_rn'):
        raise StopRun('MODEL_OR_ARM_OUTSIDE_RUN')
    if not p.get('pages') or len(p['pages']) != len(set(p['pages'])):
        raise StopRun('FROZEN_COHORT_REQUIRED')
    validate_run_budgets(p)
    if p['sdk_retries'] != 0:
        raise StopRun('SETTINGS_OUTSIDE_RELEASE')
    if set(p['physical_caps']) != set(p['models']):
        raise StopRun('MODEL_CAPS_MISMATCH')
    caps = p['physical_caps'][model]
    if any(set(c) != {'full', 'direct_rn'} or any(type(x) is not int or x <= 0 for x in c.values())
           for c in p['physical_caps'].values()):
        raise StopRun('EXPLICIT_POSITIVE_ARM_CAPS_REQUIRED')
    if sum(sum(v.values()) for v in p['physical_caps'].values()) != p['total_physical_cap']:
        raise StopRun('TOTAL_CAP_MISMATCH')
    verify_release(p['release_manifest'], p['release_sha256'])
    for file, digest in p['input_bindings'].items():
        if sha(file) != digest:
            raise StopRun('RUN_INPUT_DRIFT')
    cohort = read(p['cohort_binding'])
    if (p['cohort_binding'] not in p['input_bindings'] or cohort['pages'] != p['pages'] or
            any(p['input_bindings'].get(file) != digest for file,digest in cohort['bindings'].items())):
        raise StopRun('SOURCE_PREPARATION_NOT_BOUND_TO_RUN')
    root = Path(p['output_root'])/model/arm
    root.mkdir(parents=True, exist_ok=True)
    lock = (root/'process.lock').open('a')
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if model_policy(model)[0] == OFFICIAL:
            client = OfficialClient(root, model, caps[arm], p['official_proxy'])
        else:
            client = LegacyClient(root, model, caps[arm])
    except BaseException:
        lock.close()
        raise
    return ScopedClient(client, lock, path, expected_sha, p, model, arm)


class ScopedClient:
    def __init__(self, client, lock, path, digest, protocol, model, arm):
        self.client, self.lock, self.path, self.digest = client, lock, path, digest
        self.protocol, self.model, self.arm = protocol, model, arm

    def call(self, stage, body, images):
        if self.lock.closed:
            raise StopRun('CLIENT_ALREADY_CLOSED')
        if sha(self.path) != self.digest:
            raise StopRun('RUN_MANIFEST_CHANGED')
        p = self.protocol
        verify_release(p['release_manifest'], p['release_sha256'])
        for file, digest in p['input_bindings'].items():
            if sha(file) != digest:
                raise StopRun('RUN_INPUT_DRIFT')
        page_prefixes = tuple('p'+str(page)+'-' for page in p['pages'])
        if body['model'] != self.model or not stage.startswith(page_prefixes):
            raise StopRun('REQUEST_OUTSIDE_BOUND_COHORT_OR_MODEL')
        if ('-direct-' in stage) != (self.arm == 'direct_rn'):
            raise StopRun('REQUEST_OUTSIDE_BOUND_ARM')
        resolved = resolve_body(p, self.model, body)
        return self.client.call(stage, resolved, images)

    def close(self):
        try:
            self.client.close()
        finally:
            self.lock.close()

    def events(self):
        return self.client.events()


def validate_run_budgets(protocol):
    budgets = protocol.get('output_budgets')
    if not isinstance(budgets, dict) or set(budgets) != set(protocol['models']):
        raise StopRun('EXPLICIT_PER_MODEL_OUTPUT_BUDGETS_REQUIRED')
    if 'max_output_tokens' in protocol:
        raise StopRun('AMBIGUOUS_LEGACY_OUTPUT_BUDGET')
    for model, budget in budgets.items():
        validate_output_tokens(model, budget)
    # One value per model applies equally to direct and DSL generation/correction.


def resolve_body(protocol, model, body):
    validate_run_budgets(protocol)
    if model not in protocol['models'] or body['model'] != model:
        raise StopRun('REQUEST_MODEL_MISMATCH')
    check_body(body)
    value = protocol['output_budgets'][model]
    if body['max_output_tokens'] not in (default_output_tokens(model), value):
        raise StopRun('REQUEST_OUTPUT_BUDGET_MISMATCH')
    result = deepcopy(body)
    result['max_output_tokens'] = value
    check_body(result)
    return result
