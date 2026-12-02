"""Read-only bounded status, never initialize clients or resume processes."""
from .common import *
from collections import Counter

def main():
 events=[json.loads(l) for l in (N/'ALL_REQUESTS.jsonl').read_text().splitlines()] if (N/'ALL_REQUESTS.jsonl').exists() else []
 start={e['request_id']:e for e in events if e['event']=='started'};closed={e['request_id'] for e in events if e['event'] in ('completed','failed')}
 rows=[read(f) for f in N.glob('pages/*/feedback/RESULT.json')];gen=[read(f) for f in N.glob('pages/*/*/GENERATION.json')]
 print(json.dumps(dict(handoff=read(N/'ACTIVE_HANDOFF.json'),perception_closed=len(list(N.glob('perception/*/RESULT.json'))),
  feedback=dict(Counter(r['status'] for r in rows)),baseline_generation=dict(Counter(r['arm']+(' available' if r['chosen'] else ' failed') for r in gen)),
  requests=dict(Counter(e['event'] for e in events)),inflight=[dict(stage=e['stage'],started=e['timestamp_utc']) for k,e in start.items() if k not in closed]),ensure_ascii=False,indent=2))
if __name__=='__main__':main()
