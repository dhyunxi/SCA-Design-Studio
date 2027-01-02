"""Compare actual CAD reuse paths against fresh builds using a saved T3 test design.

Never reads provider settings or calls a model. Existing designs are read only.
"""
import argparse
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--state', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--definitions', action='store_true')
    parser.add_argument('--model-state', action='store_true')
    args = parser.parse_args()
    state = json.loads(args.state.read_text(encoding='utf-8'))
    design = deepcopy(state['draft']['design'])
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    os.environ.update(SCA_API_HOME=str(out / 'unused-settings'), SCA_PROJECTS_DIR=str(out / 'unused-designs'))
    sys.path.insert(0, str(ROOT / '需求工作台'))
    import geometry
    import execution
    import assembly_check
    from measure_t2 import boolean, volume
    from measure_t3 import verify
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut

    report = dict(status='running', model_calls=0, credentials_read=False, trials=[], comparisons=[],
                  source_state_sha256=hashlib.sha256(args.state.read_bytes()).hexdigest(),
                  code_sha256=hashlib.sha256((ROOT / '需求工作台/execution.py').read_bytes()).hexdigest(),
                  scope='Whole-model CAD cache correctness; no timing improvement or per-body incremental claim')

    def save():
        (out / 'comparison-report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')

    def trial(name, d, expected_mode, references=(), force=False, changed=False, oracle=None, actions=None, identities=None):
        stage_dir = out / 'evidence' / name
        stages = []
        started = monotonic()
        def progress(stage):
            stages.append(stage)
            print(json.dumps(dict(trial=name, stage=stage)), flush=True)
        result = geometry.build(d, stage_dir / 'build', progress=progress, references=references, force=force)
        row = dict(name=name, seconds=round(monotonic()-started, 3),
                   mode=result['execution']['reused'], stages=stages,
                   build_report=result['execution']['build_report'])
        report['trials'].append(row)
        save()
        if row['mode'] != expected_mode or row['build_report']['mode'] != expected_mode:
            raise ValueError('Unexpected cache execution mode: ' + name)
        if {o['id'] for o in row['build_report']['occurrences']} != (identities or {'shell', 'tray'}):
            raise ValueError('Lost occurrence identity in build report: ' + name)
        if 'checking' not in stages:
            raise ValueError('Current-request inspection was not observed: ' + name)
        if oracle is None:
            comparison = verify(stage_dir, 'grip_opening', parameters=dict(width=120, grip_x=45) if changed else None)
            row['independent_geometry_passed'] = comparison['comparison_passed']
        else:
            actual, _ = assembly_check.load(stage_dir / 'build/model.step')
            differences = {key:dict(extra_mm3=volume(boolean(BRepAlgoAPI_Cut, actual[key], oracle[key])),
                                   missing_mm3=volume(boolean(BRepAlgoAPI_Cut, oracle[key], actual[key]))) for key in oracle}
            row['independent_geometry_passed'] = set(actual)==set(oracle) and all(max(v.values())<=.001 for v in differences.values())
            (stage_dir/'independent-extra.json').write_text(json.dumps(differences,indent=2),encoding='utf-8')
        if not row['independent_geometry_passed']:
            raise ValueError('Independent geometry comparison failed: ' + name)
        if actions is not None:
            actual_actions={entry['body']:entry['action'] for entry in row['build_report']['definitions']}
            if actual_actions!=actions:raise ValueError('Unexpected independent definition actions: '+name)
        row['pair_ok'] = result['pair']['ok']
        if not row['pair_ok']:
            raise ValueError('Source/package/STEP pair check failed: ' + name)
        folder = stage_dir / 'build'
        meta = dict(sdk=result['execution']['sdk'], pair_ok=True,
                    hashes={f.name:execution.digest(f) for f in folder.iterdir() if f.is_file()})
        if args.model_state:
            from design_kit import model_state
            candidate=dict(design=d,build=name,report=result,hashes=meta['hashes'])
            projected=model_state.project(dict(id=state['id'],revision=len(report['trials']),draft=candidate,history=[]))
            if projected['issues'] or projected['last_successful'] is None:
                raise ValueError('Actual artifact did not produce a consistent model state: '+name)
            if {o['occurrence_id'] for o in projected['occurrences']}!=(identities or {'shell','tray'}):
                raise ValueError('Model state lost occurrence identity: '+name)
            if projected['last_successful']['step_sha256']!=execution.digest(folder/'model.step'):
                raise ValueError('Model state artifact digest mismatch: '+name)
            occurrence=projected['occurrences'][0]
            definition=next(o for o in projected['definitions'] if o['definition_id']==occurrence['definition_id'])
            reference=dict(model_id=projected['model_id'],revision=projected['revision'],
                           occurrence_id=occurrence['occurrence_id'],feature_id=definition['feature_ids'][0])
            model_state.resolve(projected,reference)
            report.setdefault('model_states',[]).append(dict(trial=name,snapshot=projected,reference=reference))
            (stage_dir/'model-state.json').write_text(json.dumps(projected,ensure_ascii=False,indent=2),encoding='utf-8')
        save()
        return folder, meta

    def compare(name, left, right):
        a, _ = assembly_check.load(left / 'model.step')
        b, _ = assembly_check.load(right / 'model.step')
        if set(a) != set(b):
            raise ValueError('STEP identities differ: ' + name)
        differences = {key:dict(extra_mm3=volume(boolean(BRepAlgoAPI_Cut, a[key], b[key])),
                               missing_mm3=volume(boolean(BRepAlgoAPI_Cut, b[key], a[key]))) for key in a}
        passed = all(max(row.values()) <= .001 for row in differences.values())
        report['comparisons'].append(dict(name=name, passed=passed, parts=differences, tolerance_mm3=.001))
        save()
        if not passed:
            raise ValueError('Reused and fresh geometry differ: ' + name)

    try:
        save()
        first, meta = trial('full-baseline', design, 'none', force=True)
        cached, _ = trial('step-reuse', design, 'step', references=[(first, meta)])
        compare('step_vs_full', cached, first)
        package_meta = deepcopy(meta)
        package_meta['pair_ok'] = False
        package, _ = trial('package-reuse', design, 'package', references=[(first, package_meta)])
        compare('package_vs_full', package, first)
        changed = deepcopy(design)
        parameter = next(p for p in changed['parameters'] if p['id'] == 'outer_width')
        parameter['value'] = 120
        invalidated, _ = trial('width-invalidates-cache', changed, 'none', references=[(first, meta)], changed=True)
        if not any(r['reason']=='source_changed' for r in report['trials'][-1]['build_report']['rejected_references']):
            raise ValueError('Source invalidation was not explained')
        full, _ = trial('full-width-120', changed, 'none', force=True, changed=True)
        compare('invalidated_vs_full', invalidated, full)
        if args.definitions:
            from measure_t3 import reference,box
            from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
            modified=deepcopy(design)
            next(p for p in modified['parameters'] if p['id']=='grip_hole_width')['value']=22
            oracle=reference(110,True)
            oracle['tray']=boolean(BRepAlgoAPI_Cut,oracle['tray'],box(65,0,20,2,2,8))
            partial,_=trial('tray-change-reuses-shell',modified,'none',references=[(first,meta)],oracle=oracle,
                            actions={'shell':'reused_definition','tray':'rebuilt_definition'})
            fresh,_=trial('full-grip-width-22',modified,'none',force=True,oracle=oracle,
                          actions={'shell':'rebuilt_definition','tray':'rebuilt_definition'})
            compare('partial_vs_full',partial,fresh)
            damaged=out/'damaged-reference'
            damaged.mkdir()
            import shutil
            for item in first.iterdir():
                if item.is_file():shutil.copy2(item,damaged/item.name)
            (damaged/'model.scadpkg').write_bytes(b'invalid cached package')
            restored,_=trial('damaged-cache-rebuilds',modified,'none',references=[(damaged,meta)],oracle=oracle,
                             actions={'shell':'rebuilt_definition','tray':'rebuilt_definition'})
            compare('damaged_cache_vs_full',restored,fresh)
            repeated=dict(title='重复定义双实例',questions=[],assumptions=[],probes=[],
                          parameters=[dict(id='width',label='边长',value=10,unit='mm')],
                          features=[dict(id='block',label='方块',expr='scad.make_box_rsolid(width,width,width)')],
                          checks=[dict(metric='x',target='2*width'),dict(metric='y',target='width'),dict(metric='z',target='width')],
                          components=[dict(id='a',label='方块A',body='block',parent='',axis='fixed',travel='0',position=['0','0','0']),
                                      dict(id='b',label='方块B',body='block',parent='a',axis='fixed',travel='0',
                                           position=['width','0','0'],contact=['width','width/2','width/2'],joint='平面固定连接')],
                          interface_policy={'auto':False,'explicit_surface':True})
            # make_box_rsolid is centered on XY, with its bottom at Z=0.
            twin_oracle=dict(a=box(-5,-5,0,10,10,10),b=box(5,-5,0,10,10,10))
            twins,twin_meta=trial('shared-body-two-instances',repeated,'none',force=True,oracle=twin_oracle,
                          actions={'block':'rebuilt_definition'},identities={'a','b'})
            if len(report['trials'][-1]['build_report']['definitions'])!=1:
                raise ValueError('Repeated body was constructed as multiple definitions')
            # Without a parent-source digest, only the verified definition package
            # is eligible. Leave the reference files and their stored report intact.
            definition_only=deepcopy(twin_meta)
            definition_only['hashes'].pop('model.py')
            twin_hit,_=trial('shared-body-definition-reuse',repeated,'none',references=[(twins,definition_only)],
                             oracle=twin_oracle,actions={'block':'reused_definition'},identities={'a','b'})
            compare('shared_definition_reuse_vs_full',twin_hit,twins)
        if args.model_state:
            from design_kit import model_state
            base=report['model_states'][0]
            wider=next(row for row in report['model_states'] if row['trial']=='width-invalidates-cache')
            try:model_state.resolve(wider['snapshot'],base['reference'])
            except ValueError:stale_rejected=True
            else:raise ValueError('Old model reference was accepted after parameter change')
            failed=model_state.project(dict(id=state['id'],revision=100,stage='failed',history=[],
                                           model_state=base['snapshot'],draft=dict(design=changed,build='',report=None,hashes={})))
            if failed['last_successful']!=base['snapshot']['last_successful']:
                raise ValueError('Failed candidate replaced the last successful artifact')
            report['model_state_checks']=dict(stale_reference_rejected=stale_rejected,failed_candidate_preserves_success=True,
                                             scope='Recorded artifact identity projection; export still verifies actual files')
        report['status'] = 'passed'
        save()
        print(json.dumps(dict(status='passed', trials=len(report['trials']), comparisons=len(report['comparisons']), model_calls=0)), flush=True)
        return 0
    except Exception as exc:
        report.update(status='stopped_on_problem', error=str(exc))
        save()
        print(json.dumps(dict(status=report['status'], error=str(exc)), ensure_ascii=False), flush=True)
        return 1
    finally:
        execution.runner.close()


if __name__ == '__main__':
    raise SystemExit(main())
