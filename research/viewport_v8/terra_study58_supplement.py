"""Read-only evidence extraction and paper tables after the Terra58 audit."""
import json
from pathlib import Path
from .terra_study58_recovery503 import N, verify
from viewport_v4.common import read, sha, now


def run():
    verify()
    audit = read(N/'AUDIT_REPORT.json')
    protocol = read(N/'PROTOCOL.json')
    evidence = {'created': now(), 'audit_sha256': sha(N/'AUDIT_REPORT.json'),
                'typecheck_failures': [], 'rejected_stages': [],
                'transport_errors': [], 'new_api_calls': 0, 'new_renders': 0}
    for page in protocol['pages']:
        for arm in ('full', 'direct_rn'):
            folder = N/arm/('page-'+page)
            for log in folder.glob('evaluation/render.log'):
                errors = [s for s in log.read_text().splitlines() if 'error TS' in s]
                if errors:
                    evidence['typecheck_failures'].append(dict(page=page, arm=arm,
                        log=str(log), sha256=sha(log), errors=errors))
            for file in folder.glob('*-*/v*.REJECTED.json'):
                raw = read(file)
                errors = raw.get('raw_wire_errors', [])
                evidence['rejected_stages'].append(dict(page=page, arm=arm,
                    file=str(file), sha256=sha(file),
                    raw_wire_valid=raw.get('raw_wire_valid'),
                    wire_errors=[{k:e.get(k) for k in ('stage','code','path','actual','message')} for e in errors],
                    other_fields={k:v for k,v in raw.items() if k not in ('raw_wire_errors','canonical')}))
    for arm in ('full', 'direct_rn'):
        for event in map(json.loads, (N/arm/'requests.jsonl').read_text().splitlines()):
            if event['event']=='failed':
                evidence['transport_errors'].append({k:event.get(k) for k in
                    ('stage','request_id','exception','http_status','usage','timestamp_utc','request_file')})
    with (N/'FAILURE_EVIDENCE.json').open('x') as f:
        json.dump(evidence,f,ensure_ascii=False,indent=2)
    lines=['Terra58：14指标配对比较与失败定位','',
        '每项比较只使用该指标在双方均有效的相同页面；不混模型、不合成总分。',
        '首次成功按初始逻辑输出是否接受且可评测统计；503传输恢复单独计入物理账本。',
        '原始失败保留。直接RN未进行生成后的代码修复；DSL允许每阶段一次结构纠错，因此不是等预算比较。','']
    for pair in audit['pairs']:
        lines += [pair['other_arm']+'：共同可评测页 '+str(pair['common_n']), '',
                  '|指标|方向|n|完整流程|比较臂|完整−比较|','|---|---|---:|---:|---:|---:|']
        for name,v in pair['metrics'].items():
            vals=[f"{v[k]:.6f}" if v[k] is not None else 'null' for k in ('full_mean','other_mean','full_minus_other')]
            lines.append('|'+name+'|'+('↓' if v['direction']=='lower' else '↑')+'|'+str(v['n'])+'|'+'|'.join(vals)+'|')
        lines += ['']
    lines += ['失败证据','', 'TypeScript失败页：'+', '.join(x['page'] for x in evidence['typecheck_failures']),
              '完整错误与逐次结构拒绝见 FAILURE_EVIDENCE.json；其内容来自保存的原始日志，不重新生成。',
              '固定20页为开发样本，单次生成；质量收益和首次成功率不能外推为普遍稳定性。']
    with (N/'PAIRED_14_METRICS.md').open('x') as f:f.write('\n'.join(lines)+'\n')
    print('supplement saved; no API or renders')


if __name__=='__main__':run()
