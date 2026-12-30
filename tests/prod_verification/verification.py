"""Compare externally measured evidence against fixed protocols. Never calls an LLM or CAD.

A passing comparison does not authenticate measurements or certify geometry.
"""
from pathlib import Path
import argparse
import hashlib
import json
import math
import sys

PROTOCOL = Path(__file__).with_name('cases.json')


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def numeric(value):
    return type(value) in (int, float) and math.isfinite(value)


def validate(protocol):
    if protocol.get('schema_version') != 1 or not protocol.get('protocol_id'):
        raise ValueError('未知或缺失的协议版本')
    cases = protocol['cases']
    if len(cases) != 3 or {c['id'] for c in cases} != {'T1', 'T2', 'T3'}:
        raise ValueError('必须包含 T1、T2、T3 三组不同结构任务')
    for case in cases:
        turns = case['turns']
        if [t['id'] for t in turns] != list(range(1, len(turns) + 1)):
            raise ValueError('用户轮次必须从1连续编号')
        if any(not t['text'].strip() for t in turns):
            raise ValueError('空用户输入')
        stages = case['stages']
        ids = [s['id'] for s in stages]
        if not stages or len(ids) != len(set(ids)):
            raise ValueError('空阶段或重复阶段ID')
        for stage in stages:
            turn = turns[stage['after_turn'] - 1]
            if turn.get('stage') != stage['id']:
                raise ValueError('阶段和用户轮次不对应')
            checks = stage['checks']
            keys = [c['id'] for c in checks]
            if not checks or len(keys) != len(set(keys)):
                raise ValueError('空检查或重复检查ID')
            for c in checks:
                if c['operator'] not in ('near', 'eq', 'le'):
                    raise ValueError('未知比较方式')
                if c['operator'] == 'eq':
                    if type(c['expected']) not in (bool, int):
                        raise ValueError('eq仅支持布尔和整数')
                elif not numeric(c['expected']):
                    raise ValueError('非有限数值期望')
                if c['operator'] == 'near' and (
                    not numeric(c.get('tolerance')) or c['tolerance'] < 0
                ):
                    raise ValueError('缺失或非法容差')
    return protocol


def find(protocol, case_id, stage_id):
    for case in protocol['cases']:
        if case['id'] == case_id:
            for stage in case['stages']:
                if stage['id'] == stage_id:
                    return case, stage
    raise ValueError('找不到任务或阶段：' + case_id + '/' + stage_id)


def template(protocol, case_id, stage_id, protocol_sha):
    _, stage = find(protocol, case_id, stage_id)
    return dict(
        schema_version=1, case=case_id, stage=stage_id,
        protocol_sha256=protocol_sha,
        provenance=dict(operator='', tool_version='', observed_at='', method=''),
        artifact=dict(path='model.step', sha256=None),
        observations={c['id']: dict(value=None, evidence=[], note='') for c in stage['checks']},
    )


def relative_file(root, value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError('缺少相对文件路径')
    path = Path(value)
    if path.is_absolute() or '..' in path.parts or ':' in value or '\\' in value:
        raise ValueError('证据路径必须使用运行目录内的相对路径和正斜杠')
    resolved = (root / path).resolve()
    if not resolved.is_relative_to(root.resolve()) or not resolved.is_file():
        raise ValueError('证据文件不存在或不在当前运行目录内：' + value)
    if not resolved.stat().st_size:
        raise ValueError('证据文件为空：' + value)
    return resolved


def compare(check, value):
    op, expected = check['operator'], check['expected']
    if op == 'eq':
        return type(value) is type(expected) and value == expected
    if not numeric(value):
        return False
    if op == 'near':
        return abs(value - expected) <= check['tolerance'] + 1e-12
    return value <= expected


def evaluate(document, root, protocol, protocol_sha):
    if document.get('schema_version') != 1:
        raise ValueError('未知测量表版本')
    _, stage = find(protocol, document['case'], document['stage'])
    problems = []
    if document.get('protocol_sha256') != protocol_sha:
        problems.append('协议摘要不符，需按当前协议重测；不能静默换期望值')
    provenance = document.get('provenance', {})
    if not isinstance(provenance, dict) or not all(
        isinstance(provenance.get(k), str) and provenance[k].strip()
        for k in ('operator', 'tool_version', 'observed_at', 'method')
    ):
        problems.append('缺少独立测量人员、工具版本、时间或方法')
    artifact = document.get('artifact', {})
    try:
        path = relative_file(root, artifact.get('path'))
        if path.suffix.lower() not in ('.step', '.stp'):
            raise ValueError('测量产物应为当前阶段STEP')
        if digest(path) != artifact.get('sha256'):
            raise ValueError('STEP摘要未填写或不匹配')
    except (ValueError, OSError, AttributeError) as exc:
        problems.append(str(exc))
    observations = document.get('observations', {})
    if not isinstance(observations, dict):
        raise ValueError('observations必须为对象')
    extra = set(observations) - {c['id'] for c in stage['checks']}
    if extra:
        problems.append('存在未知检查ID：' + ', '.join(sorted(extra)))
    rows = []
    for check in stage['checks']:
        row = observations.get(check['id'])
        result = dict(id=check['id'], label=check['label'], status='pending')
        if not isinstance(row, dict) or row.get('value') is None:
            result['reason'] = '未测量或缺项'
        else:
            evidence = row.get('evidence')
            try:
                if not isinstance(evidence, list) or not evidence:
                    raise ValueError('缺少独立测量出处')
                for name in evidence:
                    if name in (artifact.get('path'), 'measurements.json', 'comparison.json'):
                        raise ValueError('请引用独立量具输出或观察记录，不能只引用产物或比较表')
                    relative_file(root, name)
                ok = compare(check, row['value'])
                result.update(status='pass' if ok else 'fail', measured=row['value'])
                if not ok:
                    result['reason'] = '类型或测量值不符合固定标准'
            except (ValueError, OSError) as exc:
                result['reason'] = str(exc)
        rows.append(result)
    passed = not problems and all(r['status'] == 'pass' for r in rows)
    return dict(
        case=document['case'], stage=document['stage'],
        protocol_sha256=protocol_sha, comparison_passed=passed,
        scope='外部测量记录的完整性与固定标准比较；未自动测量或认证几何、过程及评分',
        problems=problems, checks=rows,
    )


def write(path, obj):
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('validate')
    init = sub.add_parser('init')
    init.add_argument('case')
    init.add_argument('stage')
    init.add_argument('--out', type=Path, required=True)
    check = sub.add_parser('evaluate')
    check.add_argument('measurements', type=Path)
    args = parser.parse_args()
    try:
        protocol = validate(read(PROTOCOL))
        sha = digest(PROTOCOL)
        if args.command == 'validate':
            print('协议有效：3组任务、9个几何阶段；未执行真实建模。')
            return 0
        if args.command == 'init':
            data = template(protocol, args.case, args.stage, sha)
            args.out.mkdir(parents=True, exist_ok=False)
            (args.out / 'observations').mkdir()
            write(args.out / 'measurements.json', data)
            print('已创建未填写测量表：' + str(args.out / 'measurements.json'))
            return 0
        document = read(args.measurements)
        report = evaluate(document, args.measurements.parent.resolve(), protocol, sha)
        write(args.measurements.parent / 'comparison.json', report)
        print('记录比较通过（仍需复核原始证据）' if report['comparison_passed'] else '未通过：存在失败、缺项、缺证据或版本不符')
        return 0 if report['comparison_passed'] else 1
    except (ValueError, KeyError, IndexError, TypeError, OSError) as exc:
        print('验收工具错误：' + str(exc), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
