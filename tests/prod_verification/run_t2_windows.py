"""Run the fixed T2 protocol with a real, locally configured provider.

This command performs paid model calls. It never prints configuration or keys.
Outputs go to a new explicit directory; existing test designs are never reused.
"""
import argparse
import json
import os
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main(case_id='T2'):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--settings-home', type=Path, required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    os.environ.update(SCA_API_HOME=str(args.settings_home.resolve()), SCA_PROJECTS_DIR=str(out / 'designs'), PYTHONUTF8='1')
    (out / 'designs').mkdir()
    sys.path.insert(0, str(ROOT / '需求工作台'))
    import provider_settings
    import workflow as wf
    import execution
    import verification
    if case_id == 'T3':
        from measure_t3 import verify
    else:
        from measure_t2 import verify
    profile = provider_settings.selected()
    protocol = verification.validate(verification.read(verification.PROTOCOL))
    case = next(c for c in protocol['cases'] if c['id'] == case_id)
    project = wf.new()
    report = dict(case=case_id, platform=sys.platform, started=datetime.now(timezone.utc).isoformat(),
                  protocol_sha256=verification.digest(verification.PROTOCOL), project_id=project.s['id'],
                  model=profile.model, status='running', turns=[], entry='workflow.Project.action')

    def safe(value):
        text = json.dumps(value, ensure_ascii=False, default=str)
        return text.replace(profile.key, '[REDACTED]') if profile.key else text

    def save():
        (out / 'execution-report.json').write_text(safe(report), encoding='utf-8')

    try:
        save()
        for turn in case['turns']:
            print(safe(dict(event='turn_start', turn=turn['id'], stage=turn['stage'])), flush=True)
            started = time.monotonic()
            project.action(dict(op='generate', text=turn['text'], mode='revise', revision=project.s['revision'], delivery='auto'))
            last = None
            while project.s['stage'] in wf.ACTIVE:
                stage = project.s['stage']
                if stage != last:
                    print(safe(dict(event='stage', stage=stage)), flush=True)
                    last = stage
                if time.monotonic() - started > 1800:
                    project.action(dict(op='stop', job=project.s['job']))
                    raise RuntimeError('Test turn exceeded the existing 1800-second budget')
                time.sleep(.3)
            s = project.s
            row = dict(turn=turn['id'], stage=turn['stage'], workflow_stage=s['stage'],
                       seconds=round(time.monotonic() - started, 2), error=s.get('error', ''), call_records=len(s.get('calls', [])))
            report['turns'].append(row)
            save()
            print(safe(row), flush=True)
            if s.get('error') or s['stage'] != 'preview':
                raise RuntimeError(s.get('error') or 'Expected a built preview; stopped for review')
            candidate = wf.current(s)
            wf.verify_files(project.dir / candidate['build'], candidate)
            stage_dir = out / 'evidence' / turn['stage']
            stage_dir.mkdir(parents=True)
            shutil.copytree(project.dir / candidate['build'], stage_dir / 'build')
            result = verify(stage_dir, turn['stage'])
            row['comparison_passed'] = result['comparison_passed']
            row['failed_checks'] = [r['id'] for r in result['checks'] if r['status'] != 'pass']
            save()
            print(safe(dict(event='independent_measurement', **row)), flush=True)
            if not result['comparison_passed']:
                raise RuntimeError('Independent ' + case_id + ' geometry comparison failed')
        report['status'] = 'geometry_stages_passed'
        save()
    except (Exception, KeyboardInterrupt) as exc:
        if isinstance(exc, KeyboardInterrupt) and project.s['stage'] in wf.ACTIVE:
            project.action(dict(op='stop', job=project.s['job']))
        report.update(status='stopped_on_problem', error=str(exc) or 'Test interrupted')
        save()
        print(safe(dict(status=report['status'], error=str(exc))), flush=True)
        return 1
    finally:
        execution.runner.close()
        wf.foresight.runner.close()
    return 0


if __name__ == '__main__':
    sys.exit(main())
