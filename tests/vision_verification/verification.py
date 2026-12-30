"""Validate frozen visual protocols and compare reviewer evidence. No model or CAD calls.

This checks files and observations supplied by an operator. It does not recognize
images, measure STEP geometry or authenticate evidence. Pair/session conclusions
also require the independent checks described in ACCEPTANCE.md.
"""
from copy import deepcopy
from pathlib import Path
import argparse
import hashlib
import json
import math
import shutil
import struct

ROOT = Path(__file__).resolve().parent
PROTOCOL = ROOT / 'protocol.json'
ROLES = {'unspecified', 'drawing', 'sketch', 'photo', 'front', 'top', 'side', 'section', 'detail'}
KINDS = {'transport', 'recognition', 'geometry', 'delivery', 'interaction', 'history'}
ARTIFACTS = {'interaction', 'requests', 'visual_evidence', 'source', 'step', 'measurements', 'state_before', 'state_after'}


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def write(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf-8')


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def numeric(value):
    return type(value) in (int, float) and math.isfinite(value)


def file(root, name):
    require(isinstance(name, str) and name and not Path(name).is_absolute() and
            '..' not in Path(name).parts and ':' not in name and '\\' not in name, '文件必须使用目录内的相对路径')
    path = root / name
    require(path.resolve().is_relative_to(root.resolve()) and path.is_file() and path.stat().st_size > 0,
            '证据文件缺失、为空或越界：' + name)
    return path


def checks(protocol, stage):
    return deepcopy(stage['checks'] + protocol['geometry_profiles'].get(stage.get('geometry_profile'), []))


def find(protocol, case_id, stage_id):
    case = next((c for c in protocol['cases'] if c['id'] == case_id), None)
    require(case is not None, '未知用例：' + case_id)
    stage = next((s for s in case['stages'] if s['id'] == stage_id), None)
    require(stage is not None, '未知阶段：' + stage_id)
    return case, stage


def validate(protocol, root=ROOT):
    require(protocol.get('schema_version') == 1 and protocol.get('protocol_id'), '协议版本无效')
    registry = protocol['images']
    require(registry and protocol['cases'], '协议没有图片或场景')
    for row in registry.values():
        path = file(root, row['path'])
        raw = path.read_bytes()
        require(raw[:8] == b'\x89PNG\r\n\x1a\n' and len(raw) >= 33 and
                struct.unpack('>II', raw[16:24]) == (row['width'], row['height']), '图像格式或尺寸不符')
        require(digest(path) == row['sha256'], '图片摘要不符：' + row['path'])
        for box in row.get('review_regions', {}).values():
            require(len(box) == 4 and all(numeric(v) for v in box) and
                    0 <= box[0] < box[2] <= row['width'] and 0 <= box[1] < box[3] <= row['height'], '评审像素区域越界')
    for row in protocol.get('invalid_files', {}).values():
        require(digest(file(root, row['path'])) == row['sha256'], '非法输入夹具摘要不符')
    case_ids = [c['id'] for c in protocol['cases']]
    require(len(case_ids) == len(set(case_ids)), '用例ID重复')
    for case in protocol['cases']:
        seen = set()
        require(case['stages'], '阶段为空')
        for stage in case['stages']:
            require(stage['id'] not in seen, '阶段ID重复')
            profile = stage.get('geometry_profile')
            require(profile is None or profile in protocol['geometry_profiles'], '几何标准不存在')
            input = stage['input']
            require(input['text'].strip() and stage['status'] == 'not_run', '空输入或把设计协议写成已执行')
            require(all(key in protocol.get('invalid_files', {}) for key in input.get('invalid_files', [])), '未知非法输入夹具')
            ids = []
            for image in input['images']:
                require(image['id'] in registry and image['role'] in ROLES, '未知图片或角色')
                name = image['upload_name']
                require(Path(name).name == name and '/' not in name and '\\' not in name and ':' not in name, '上传名必须是文件名')
                ids.append(image['id'])
            require(len(ids) == len(set(ids)), '同一阶段重复图片')
            for key in ('replacement_source', 'reuse_source'):
                if input.get(key):
                    reference, image_id = input[key].split(':')
                    ref_case, ref_stage = reference.split('/')
                    require(ref_case == case['id'] and ref_stage in seen and image_id in registry,
                            '换图引用必须指向同用例的前序阶段')
                    _, origin = find(protocol, ref_case, ref_stage)
                    require(image_id in [r['id'] for r in origin['input']['images']], '引用不是前序阶段的图片')
                    require(origin['session'] == stage['session'], '版本重用必须在同一会话')
            seen.add(stage['id'])
            rows = checks(protocol, stage)
            require(rows and len(rows) == len({r['id'] for r in rows}), '检查项为空或重复')
            for row in rows:
                require(row['kind'] in KINDS and row['operator'] in ('eq', 'near', 'le'), '未知检查类别或比较方式')
                if row['operator'] == 'eq':
                    require(type(row['expected']) in (bool, int), 'eq只比较布尔或整数')
                else:
                    require(numeric(row['expected']), '期望值不是有限数值')
                if row['operator'] == 'near':
                    require(numeric(row.get('tolerance')) and row['tolerance'] >= 0, '容差无效')
            required = stage['required_artifacts']
            require(required and set(required) <= ARTIFACTS, '未知证据类型')
            if profile:
                require({'step', 'source', 'measurements'} <= set(required), '几何阶段缺少独立验收证据')
        for pair in case.get('comparisons', []):
            stages = [find(protocol, case['id'], key)[1] for key in pair['stages']]
            require(len(stages) == 2, '对照应包含两个阶段')
            if pair.get('same_prompt'):
                require(stages[0]['input']['text'] == stages[1]['input']['text'], '对照提示不相同')
            require(stages[0]['session'] != stages[1]['session'], '独立对照不能复用会话')
            first = [r['id'] for r in stages[0]['input']['images']]
            second = [r['id'] for r in stages[1]['input']['images']]
            if pair['kind'] == 'independent_ab':
                require(first != second and [registry[i]['sha256'] for i in first] !=
                        [registry[i]['sha256'] for i in second], 'A/B没有真实图片差异')
            elif pair['kind'] == 'order_invariance':
                require(first != second and set(first) == set(second), '顺序对照图片集不一致')
            else:
                raise ValueError('未知对照类型')
    return protocol


def initialize(protocol, case_id, stage_id, out, protocol_sha, root=ROOT):
    case, stage = find(protocol, case_id, stage_id)
    out.mkdir(parents=True, exist_ok=False)
    for directory in ('input', 'review', 'evidence'):
        (out / directory).mkdir()
    inputs = []
    for slot, row in enumerate(stage['input']['images'], 1):
        image = protocol['images'][row['id']]
        name = 'input/' + str(slot).zfill(2) + '-' + row['upload_name']
        shutil.copyfile(file(root, image['path']), out / name)
        inputs.append(dict(slot=slot, path=name, sha256=image['sha256'], role=row['role'], image_id=row['id']))
    invalid_inputs = []
    for key in stage['input'].get('invalid_files', []):
        row = protocol['invalid_files'][key]
        name = 'input/' + Path(row['path']).name
        shutil.copyfile(file(root, row['path']), out/name)
        invalid_inputs.append(dict(id=key, path=name, sha256=row['sha256']))
    (out/'input/prompt.txt').write_text(stage['input']['text'] + '\n', encoding='utf-8')
    write(out/'input/files.json', inputs)
    write(out/'review/run-plan.json', dict(case=case_id, stage=stage_id, session=stage['session'],
          case_setup=case.get('setup'), stage_setup=stage.get('setup'),
          reference_actions={k:stage['input'][k] for k in ('replacement_source', 'reuse_source') if k in stage['input']}))
    document = dict(schema_version=1, case=case_id, stage=stage_id, protocol_sha256=protocol_sha,
                    provenance=dict(operator='', tool_version='', observed_at='', method=''),
                    configuration=dict(application_commit='', platform='', provider='', requested_model='', reported_model=None,
                                       protocol='', sdk_version='', reasoning='', output_limit=None),
                    session_id='', input_model_revision=None, output_build=None, inputs=inputs, invalid_inputs=invalid_inputs,
                    artifacts={k:dict(path=None, sha256=None) for k in stage['required_artifacts']},
                    observations={r['id']:dict(value=None, evidence=[], note='') for r in checks(protocol, stage)})
    write(out/'review/measurements.json', document)
    return document


def compare(row, value):
    if row['operator'] == 'eq':
        return type(value) is type(row['expected']) and value == row['expected']
    if not numeric(value):
        return False
    if row['operator'] == 'near':
        return abs(value-row['expected']) <= row['tolerance']+1e-12
    return value <= row['expected']


def evaluate(protocol, document, root, protocol_sha):
    case, stage = find(protocol, document['case'], document['stage'])
    problems = []
    def attempt(fn):
        try:
            fn()
        except (ValueError, OSError, KeyError, TypeError) as exc:
            problems.append(str(exc))
    attempt(lambda:require(document.get('schema_version') == 1 and document.get('protocol_sha256') == protocol_sha, '协议版本或摘要不符'))
    provenance = document.get('provenance') or {}
    configuration = document.get('configuration') or {}
    require(isinstance(provenance, dict) and isinstance(configuration, dict), '来源与环境记录必须为对象')
    for name in ('operator', 'tool_version', 'observed_at', 'method'):
        attempt(lambda n=name:require(isinstance(provenance.get(n), str) and provenance[n].strip(), '缺少测量来源：'+n))
    for name in ('application_commit', 'platform', 'provider', 'requested_model', 'protocol', 'sdk_version'):
        attempt(lambda n=name:require(isinstance(configuration.get(n), str) and configuration[n].strip(), '缺少环境：'+n))
    attempt(lambda:require(isinstance(document.get('session_id'), str) and document['session_id'].strip(), '缺少实际会话ID'))
    prior_stages = case['stages'][:case['stages'].index(stage)]
    has_prior = any(p['session'] == stage['session'] for p in prior_stages) or (case.get('setup') or {}).get('session') == stage['session']
    if has_prior:
        attempt(lambda:require(isinstance(document.get('input_model_revision'), str) and document['input_model_revision'].strip(), '接续阶段缺少实际输入模型版本'))
    expected = stage['input']['images']
    actual = document.get('inputs', [])
    attempt(lambda:require(isinstance(actual, list) and len(actual) == len(expected), '输入图片数量不符'))
    for i, row in enumerate(expected):
        def verify_image(index=i, wanted=row):
            item = actual[index]
            pinned = protocol['images'][wanted['id']]['sha256']
            require(item['slot'] == index+1 and item['image_id'] == wanted['id'] and item['role'] == wanted['role'], '图片slot或角色不符')
            require(item['sha256'] == pinned and digest(file(root, item['path'])) == pinned, '输入图片字节与固定协议不符')
        try:
            verify_image()
        except (ValueError, OSError, KeyError, TypeError, IndexError) as exc:
            problems.append(str(exc))
    invalid = document.get('invalid_inputs', [])
    wanted_invalid = stage['input'].get('invalid_files', [])
    attempt(lambda:require(isinstance(invalid, list) and len(invalid) == len(wanted_invalid), '非法输入夹具数量不符'))
    for i, key in enumerate(wanted_invalid):
        def verify_invalid(index=i, wanted=key):
            item = invalid[index]
            pinned = protocol['invalid_files'][wanted]['sha256']
            require(item['id'] == wanted and item['sha256'] == pinned and digest(file(root,item['path'])) == pinned, '非法输入夹具不符')
        try:
            verify_invalid()
        except (ValueError, OSError, KeyError, TypeError, IndexError) as exc:
            problems.append(str(exc))
    artifacts = document.get('artifacts') or {}
    require(isinstance(artifacts, dict), 'artifacts必须为对象')
    for name in stage['required_artifacts']:
        def verify_artifact(key=name):
            row = artifacts[key]
            path = file(root, row['path'])
            require(not row['path'].startswith(('input/', 'review/')), '产物不能引用输入或评审模板')
            require(row['sha256'] == digest(path), '产物摘要不符：'+key)
            if key == 'step':
                require(path.suffix.lower() in ('.step', '.stp') and document.get('output_build'), '缺少当前build或STEP产物')
        attempt(verify_artifact)
    observations = document.get('observations') or {}
    require(isinstance(observations, dict), 'observations必须为对象')
    rows = checks(protocol, stage)
    attempt(lambda:require(set(observations) <= {r['id'] for r in rows}, '存在未知检查ID'))
    results = []
    for row in rows:
        record = observations.get(row['id']) or {}
        if not isinstance(record, dict):record = {}
        status, reason = 'pending', '未测量或未观察'
        if record.get('value') is not None:
            try:
                evidence = record.get('evidence')
                require(isinstance(evidence, list) and evidence, '缺少独立证据')
                for name in evidence:
                    require(isinstance(name, str) and not name.startswith(('input/', 'review/')) and name not in
                            [v.get('path') for k,v in artifacts.items() if k in ('step','source') and isinstance(v, dict)], '不能以输入、模板或模型源码代替观察证据')
                    file(root, name)
                status = 'pass' if compare(row, record['value']) else 'fail'
                reason = '' if status == 'pass' else '类型或测量值不符'
            except (ValueError, OSError, TypeError) as exc:
                reason = str(exc)
        results.append(dict(id=row['id'], kind=row['kind'], status=status, reason=reason))
    return dict(case=document['case'], stage=document['stage'], comparison_passed=not problems and all(r['status']=='pass' for r in results),
                scope='仅比较人工/独立量具提交的记录，不自动识图、测量几何、认证证据或裁定分数；对照关系另行核验',
                protocol_sha256=protocol_sha, problems=problems, checks=results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('validate')
    init = commands.add_parser('init')
    init.add_argument('case')
    init.add_argument('stage')
    init.add_argument('--out', required=True, type=Path)
    check = commands.add_parser('evaluate')
    check.add_argument('measurements', type=Path)
    args = parser.parse_args()
    try:
        protocol = validate(read(PROTOCOL))
        if args.command == 'validate':
            print(f"协议有效：{len(protocol['cases'])}类场景，{sum(len(c['stages']) for c in protocol['cases'])}阶段，{len(protocol['images'])}张固定图片；真实任务未执行。")
        elif args.command == 'init':
            initialize(protocol, args.case, args.stage, args.out, digest(PROTOCOL))
            print('已建立独立输入与空白评审表；仅上传input中的当前图片，不向模型提供review或协议答案。')
        else:
            root = args.measurements.resolve().parent.parent
            result = evaluate(protocol, read(args.measurements), root, digest(PROTOCOL))
            write(root/'review/comparison.json', result)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0 if result['comparison_passed'] else 1
    except (ValueError, OSError, KeyError, TypeError, IndexError) as exc:
        print(str(exc))
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
