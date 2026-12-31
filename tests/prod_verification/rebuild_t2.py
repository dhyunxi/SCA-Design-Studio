"""Rebuild a delivered T2 source set in a fresh directory, without model calls."""
import argparse
import contextlib
import io
import json
import os
from pathlib import Path
import re
import shutil


def main(case_id='T2'):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--d', type=float)
    parser.add_argument('--w', type=float)
    parser.add_argument('--outer-width', type=float)
    args = parser.parse_args()
    if case_id == 'T3' and (args.d is not None or args.w is not None):
        parser.error('T3 rebuild uses its delivered parameters, without T2 d/w overrides')
    if case_id != 'T3' and args.outer_width is not None:
        parser.error('outer-width is a T3 experiment')
    source = args.source.resolve()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    folder = out / 'build'
    folder.mkdir()
    for path in [source / 'model.py', *sorted(source.glob('unit[0-9]*.py'))]:
        shutil.copy2(path, folder / path.name)
    parameters = None
    overrides = []
    if args.d is not None or args.w is not None:
        if args.d is None or args.w is None:
            parser.error('Supply both d and w for a parameter experiment')
        parameters = (args.d, args.w)
        overrides = [('d', args.d), ('w', args.w)]
    if args.outer_width is not None:
        # T3's final user instruction fixes the grip at X=45..65. Only width changes.
        parameters = dict(width=args.outer_width, grip_x=45.0)
        overrides = [('outer_width', args.outer_width)]
    if overrides:
        model = folder / 'model.py'
        text = model.read_text(encoding='utf-8')
        for name, value in overrides:
            pattern = r"(scad\.var\(['\"]" + name + r"['\"],\s*)[-+0-9.eE]+"
            text, count = re.subn(pattern, lambda match: match[1] + repr(value), text)
            if count != 1:
                raise ValueError('Expected a single authoritative source parameter: ' + name)
        model.write_text(text, encoding='utf-8')
    os.chdir(folder)
    log = io.StringIO()
    try:
        with contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
            import simplecadapi as scad
            from simplecadapi.runtime import run_notebook
            from simplecadapi.exporter import export_product_package_to_step
            result = run_notebook(folder / 'model.py', cache=False)
            scad.capture(result.definition, folder / 'model.scadpkg')
            export_product_package_to_step(folder / 'model.scadpkg', folder / 'model.step')
        if case_id == 'T3':
            from measure_t3 import verify
            comparison = verify(out, 'grip_opening', parameters=parameters)
        else:
            from measure_t2 import verify
            comparison = verify(out, 'wheel_width_change', parameters=parameters)
        report = dict(independent_source_rebuild=True, parameters=parameters,
                      comparison_passed=comparison['comparison_passed'])
        (out / 'rebuild-report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
        print(json.dumps(report))
        return 0 if comparison['comparison_passed'] else 1
    finally:
        (out / 'rebuild.log').write_text(log.getvalue(), encoding='utf-8')


if __name__ == '__main__':
    raise SystemExit(main())
