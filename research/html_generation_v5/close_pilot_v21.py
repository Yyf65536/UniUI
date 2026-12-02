"""Archive observed manual review and both terminal length failures; no API calls."""
from datetime import datetime, timezone
from pathlib import Path
from collections import Counter
import fcntl, json
from viewport_v4.common import ROOT, read, save, sha
from .accounting import account


def main():
    run=ROOT/'outputs/html20-v21-source-ink-20261110'
    review=ROOT/'outputs/html20-v21-review-20261110'
    final=run/'PILOT_FINAL_CLOSURE.json';assert not final.exists()
    prior=read(run/'PILOT_CLOSURE.json')
    assert all(sha(f)==h for f,h in prior['bindings'].items())
    for f in [ROOT/'outputs/html20-v21-launch.lock',run/'run.lock']:
        with f.open('a') as lock:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    notes={
        ('gpt-5.6-luna','1492'):'Code path wraps; EAS sentence is displaced below code with punctuation artifacts. Colored links/italics are lost. Headings are heavy and section spacing is inaccurate.',
        ('gpt-5.6-luna','1963'):'Hero and product grid remain recognizable. Hero white border absent; category arrows fall below labels, sidebar spacing accumulates, newsletter extends beyond its panel. Product names use sans-serif and some footer labels wrap.',
        ('glm-5.3-flash','1492'):'Severe inline fragmentation: links, menu words and punctuation occupy separate short lines. Code block floats away from surrounding paragraph and pushes text. Large section gaps remain.',
        ('glm-5.3-flash','1963'):'Main panel and four products remain; sidebar item gaps are uneven, several labels wrap. Product labels are sans-serif and break into many short lines. Hero white border is absent.',
        ('glm-5.3-flash','2818'):'Four item groups and narrow description column remain legible. Dense serif body, long tags wrapping across multiple lines, and footer navigation line break remain visible. No missing full-page capture.',
        ('deepseek-v4.1-flash','1492'):'Paragraphs and headings are more coherent than the fragmented GLM output, but inline code remains detached and the EAS sentence is displaced. Several section gaps and menu punctuation artifacts remain.',
        ('deepseek-v4.1-flash','1963'):'Hero white frame and four products remain visible. Sidebar backgrounds/borders are prominent, labels use italic serif, last product wraps more than neighbors, and newsletter slightly exceeds the sidebar background.'}
    images=[];bindings={}
    for (model,page),note in notes.items():
        f=run/model/'full'/f'page-{page}'/'final/render/GeneratedScreen.png'
        images.append(dict(model=model,page=page,file=str(f),sha256=sha(f),observed=note));bindings[str(f)]=sha(f)
    viewer=ROOT/'outputs/html20-v21-pilot-acceptance-20261110/VIEWER.png'
    bindings[str(viewer)]=sha(viewer)
    manual=review/'PILOT_MANUAL_VISUAL_REVIEW.json';assert not manual.exists()
    save(manual,dict(status='completed_candidate_rejected',reviewed_utc=datetime.now(timezone.utc).isoformat(),
        successful_full_images=images,viewer=str(viewer),
        failed_no_full_capture=[dict(model=m,page='2818') for m in ['gpt-5.6-luna','deepseek-v4.1-flash']],
        limit='Seven successful full captures and acceptance viewer inspected. No claim that every Direct capture was independently visually inspected. Visual notes do not substitute for paired full-frame metrics.',
        bindings=bindings))
    events=[json.loads(s) for f in run.rglob('requests.jsonl') for s in f.read_text().splitlines()]
    counts=Counter(e['event'] for e in events)
    started={e['request_id'] for e in events if e['event']=='started'}
    ended={e['request_id'] for e in events if e['event'] in ('completed','failed')}
    assert len(started)==135 and started==ended and counts['completed']==133 and counts['failed']==2
    failure_rows=[];failure_bindings={}
    for e in events:
        if e['event']!='failed':continue
        f=Path(e['error_file']);error=read(f);failure_bindings[str(f)]=sha(f)
        same=[x for x in events if x['stage']==e['stage'] and x['model']==e['model'] and x['event']=='started']
        assert not e['retryable'] and len(same)==1 and error['provider_outcome']=='observed_length_terminal'
        failure_rows.append(dict(model=e['model'],request_id=e['request_id'],stage=e['stage'],
            error_file=str(f),usage=error.get('usage'),billed_cost_usd=error.get('amount_usd'),transport=error['transport'],
            outcome='DSL group failure; page2818 not rendered.' if e['model'].startswith('deepseek') else 'Direct preview correction failed; previously valid first generation retained by the frozen fallback rule.',
            classification='Observed output length terminal, not transient transport failure; no retry.',physical_attempts_for_logical_call=1))
    diagnosis=review/'LENGTH_TERMINAL_DIAGNOSIS.json';assert not diagnosis.exists()
    save(diagnosis,dict(status='diagnosed',failures=failure_rows,
        rationale='DeepSeek used30072 reasoning tokens within32768 output tokens; only2695 visible-text tokens were reported. Increasing visible output verbosity is not the evidenced explanation. Repeated source record labels/cautions are a concrete removable input redundancy. Lossless packing is a candidate hypothesis, not proof it will reduce reasoning length.',
        limits='Known failed-call usage is saved separately because legacy accounting totals include only completed-call usage. Token aliases must not be added. Cost remains unknown. Original raw responses and failures remain unchanged.',bindings=failure_bindings))
    closure_bindings={str(f):sha(f) for f in [run/'PILOT_CLOSURE.json',manual,diagnosis,Path(__file__).resolve()]}
    save(final,dict(closed_utc=datetime.now(timezone.utc).isoformat(),status='closed_not_expanded',selected_uniform_method='v11',
        observed_cells=45,rendered_cells=39,full_success=7,direct_success=9,total_pairs=9,new_physical_calls=135,
        api_completed_attempts=133,api_failed_attempts=2,recovered_transport_calls=0,inflight=[],
        conclusion='V21 failed success and uniform improvement gates. Luna and DeepSeek each lose page2818. GLM has a small positive full paired delta but cannot justify adopting a model mixture. No same20 expansion.',
        next_candidate='V22 joint width/ink/light-weight evidence plus validated V20 text line-box/surface contract, with lossless shared perception record packing. Freeze integrated offline proof and adoption criteria before fresh paired calls.',
        bindings=closure_bindings))
    old=ROOT/'outputs/html20-continuous-through-v20-accounting-20261110.json'
    roots=[Path(p) for p in read(old)['roots']]+[run]
    output=ROOT/'outputs/html20-continuous-through-v21-accounting-20261110.json';assert not output.exists()
    account(roots,output)
    assert read(output)['unique_physical_calls']==2841 and not read(output)['inflight']
    print(dict(status='closed_not_expanded',new_physical_calls=135,known_failed_attempts=2,cumulative_unique_calls=2841))


if __name__=='__main__':main()
