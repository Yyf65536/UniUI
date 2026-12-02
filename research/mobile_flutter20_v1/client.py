"""Frozen official Responses transport with Flutter20 scope/window guards.

Only check/event are overridden. The inherited call/complete methods retain the
three transport attempts, output-length ladder, alias checks and raw receipts.
The parent runner must schedule at most two concurrent generate() calls.
"""
from datetime import datetime, timezone
from pathlib import Path
import fcntl
import json

from mobile_responses_v5.client import (
    Client as ResponsesClient, FrozenClient, MODEL, WIRE_MODEL, ENDPOINT,
)
from html_generation_v5.length_policy_v2 import LADDERS, stream_deadline_seconds
from viewport_v3_live.client import StopRun
from viewport_v4.common import read, save, sha

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ROOT = ROOT / 'outputs/mobile-flutter20-v1-20261118'
START = datetime.fromisoformat('2026-11-18T18:00:00+08:00')
END = datetime.fromisoformat('2026-11-19T09:00:00+08:00')


class WindowClosed(BaseException):
    """Drain the runner; do not turn the cutoff into a page repair."""


def require_dispatch(cap=32768, now=None):
    current = now or datetime.now(timezone.utc)
    if current < START:
        raise WindowClosed('BEFORE_AUTHORIZED_NIGHT_WINDOW')
    if (END - current).total_seconds() <= stream_deadline_seconds(MODEL, cap) + 240:
        raise WindowClosed('CUTOFF_HEADROOM_RESERVED')


def check_protocol(root=DEFAULT_ROOT):
    """Read-only validation, safe before constructing a credentialed client.

    PROTOCOL requires the frozen transport's models/length_ladders/official_protocol,
    input_bindings, run_root, pages, physical_cap=80 and logical_cap=40. Bind this
    file, direct.py, SOURCES.json, REUSE_SELECTION.json and every source reference.
    official_protocol must bind endpoint, wire_model and expected_response_model.
    """
    root = Path(root).resolve()
    manifest = root / 'PROTOCOL.json'
    protocol = read(manifest)
    if root != DEFAULT_ROOT.resolve() or Path(protocol['run_root']).resolve() != root:
        raise StopRun('OUTSIDE_FLUTTER20_ROOT')
    if protocol['models'] != [MODEL] or protocol['length_ladders'] != LADDERS:
        raise StopRun('FROZEN_MODEL_OR_LADDER_CHANGED')
    if protocol['physical_cap'] != 80 or protocol['logical_cap'] != 40:
        raise StopRun('FROZEN_CAP_CHANGED')
    if protocol['max_concurrency'] != 2 or protocol['canvas'] != [375, 642]:
        raise StopRun('FROZEN_CONCURRENCY_OR_CANVAS_CHANGED')
    window = protocol['time_window']
    if (datetime.fromisoformat(window['start']) != START
            or datetime.fromisoformat(window['end']) != END
            or window['deadline_headroom_seconds'] != 'stream deadline + 240 before each physical attempt'):
        raise StopRun('FROZEN_DISPATCH_WINDOW_CHANGED')
    sources = read(root / 'SOURCES.json')
    pages = protocol['pages']
    selected = [str(row['page']) for row in read(root / 'REUSE_SELECTION.json')]
    if (len(pages) != 20 or len(set(pages)) != 20 or pages != selected
            or set(pages) != set(sources)):
        raise StopRun('FROZEN_COHORT_CHANGED')
    bindings = protocol['input_bindings']
    required = [Path(__file__), Path(__file__).with_name('direct.py'),
                root / 'SOURCES.json', root / 'REUSE_SELECTION.json',
                Path(protocol['official_protocol'])]
    for entry in sources.values():
        reference = Path(entry['receipt']['reference'])
        if (entry['preflight']['canvas'] != [375, 642]
                or entry['receipt']['canvas'] != [375, 642]
                or entry['receipt'].get('source_only') is not True
                or sha(reference) != entry['receipt']['reference_sha256']):
            raise StopRun('SOURCE_CANVAS_OR_REFERENCE_DRIFT')
        required.append(reference)
    for path in required:
        if bindings.get(str(path)) != sha(path):
            raise StopRun('MISSING_OR_CHANGED_BINDING:' + str(path))
    for path, expected in bindings.items():
        if sha(path) != expected:
            raise StopRun('INPUT_DRIFT:' + path)
    official = read(protocol['official_protocol'])
    if (official['endpoint'] != ENDPOINT or official['wire_model'] != WIRE_MODEL
            or official['expected_response_model'] != WIRE_MODEL):
        raise StopRun('OFFICIAL_RESPONSES_BINDING_CHANGED')
    return protocol


class Client(ResponsesClient):
    def check(self, stage, body):
        check_protocol(self.run_root)
        if (self.run_root / 'DISPATCH_STOP.json').exists():
            raise StopRun('PEER_STOP_DRAIN_ONLY')
        # Bypass only the old mobile window, retaining all frozen provenance,
        # unchanged-request, in-flight and provider-stop checks.
        FrozenClient.check(self, stage, body)
        allowed = {f'p{page}-direct-{phase}' for page in self.protocol['pages']
                   for phase in ('initial', 'repair')}
        if stage not in allowed or body['max_output_tokens'] != 32768:
            raise StopRun('OUTSIDE_DIRECT_INITIAL_OR_COMPILER_REPAIR')
        page, phase = stage[1:].split('-direct-')
        expected = self.run_root / 'pages' / page / 'direct' / phase
        if self.root.resolve() != expected.resolve():
            raise StopRun('CLIENT_FOLDER_SCOPE_CHANGED')
        require_dispatch()

    def event(self, value):
        # A separate reservation lock serializes dispatch with global stops.
        # FrozenClient.event retains its own fsynced accounting lock/ledgers.
        with (self.run_root / 'dispatch.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if value.get('event') == 'started':
                check_protocol(self.run_root)
                for name in ('PROVIDER_STOP.json', 'DISPATCH_STOP.json'):
                    if (self.run_root / name).exists():
                        raise StopRun('GLOBAL_STOP_DRAIN_ONLY')
                require_dispatch(value['wire_max_tokens'])
                ledger = self.run_root / 'ALL_REQUESTS.jsonl'
                events = [json.loads(s) for s in ledger.read_text().splitlines()] if ledger.exists() else []
                closed = {e['request_id'] for e in events if e['event'] in ('completed', 'failed')}
                if sum(e['event'] == 'started' and e['request_id'] not in closed for e in events) >= 2:
                    raise StopRun('MAX_CONCURRENCY_TWO')
            if value.get('outcome') == 'policy_refusal':
                save(self.run_root / 'PROVIDER_STOP.json', dict(
                    outcome='policy_refusal', stage=value.get('stage'), client_folder=str(self.root)))
            return FrozenClient.event(self, dict(value, provider='deepseek_official',
                                                endpoint=ENDPOINT, wire_model=WIRE_MODEL))
