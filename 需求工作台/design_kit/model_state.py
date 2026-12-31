"""Read-only model/parameter projection over existing project and design records.

Project revision remains the optimistic edit token. Model revision reuses the
existing requirement-state fingerprint; this projection creates no second CAD
parameter authority and never reads artifacts or provider settings.
"""
from copy import deepcopy
import requirement_state


def artifact(entry):
    if not entry:return None
    report=entry.get('report') or {};hashes=entry.get('hashes') or {}
    pair=report.get('pair') or {}
    required=(report.get('criteria') or {}).get('required',{}).get('state')
    if not (entry.get('build') and report.get('valid') and pair.get('ok')
            and hashes.get('model.step') and report.get('sha256')==hashes['model.step']
            and hashes.get('model.py') and pair.get('source')==hashes['model.py']
            and required in ('pass','none')):return None
    return dict(revision=requirement_state.revision(entry['design']),build=entry['build'],
                step_sha256=hashes['model.step'],source_sha256=hashes['model.py'],
                evidence='recorded_metadata; file verification remains required at export')


def project(state):
    history=state.get('history') or []
    entry=state.get('draft') or (history[-1] if history else {})
    design=entry.get('design') or {}
    prior=state.get('model_state') or {}
    success=artifact(entry)
    if success is None:
        success=prior.get('last_successful') if prior.get('model_id')==state['id'] else None
        if success is None:success=next((a for old in reversed(history) if (a:=artifact(old))),None)
    result=dict(schema_version=1,model_id=state['id'],project_revision=state.get('revision',0),
                revision=requirement_state.revision(design) if design.get('features') else None,
                last_successful=deepcopy(success),parameters=[],definitions=[],occurrences=[],features=[],issues=[])
    if not design.get('features'):return result
    try:
        import assembly
        from geometry import parse
        values=assembly.parameters(design)
        rows,read_only=assembly.dimension_roles(design)
        for parameter in design['parameters']:
            key=parameter['id']
            result['parameters'].append(dict(id=key,label=parameter.get('label',key),value=values[key],
                                            unit=parameter.get('unit',''),role='driver',
                                            editable=key not in read_only,authority='design.parameters',
                                            origin=parameter.get('origin','unknown')))
        known=set(values)
        for readout in design.get('readouts',[]):
            if readout['id'] in known:
                raise ValueError('派生读数与驱动参数ID重复。')
            _,refs,value=parse(readout['target'],set(values),values)
            result['parameters'].append(dict(id=readout['id'],label=readout.get('label',readout['id']),
                                            unit=readout.get('unit',''),value=value,role='readout',editable=False,
                                            expression=readout['target'],inputs=sorted(refs),authority='design.readouts'))
            known.add(readout['id'])
        deps,owners=assembly.dependencies(design)
        result['features']=[dict(id=f['id'],inputs=sorted(owners[f['id']])) for f in design['features']]
        if design.get('components'):
            rows,definitions=assembly.layout(design)
            result['definitions']=[dict(body_id=body,definition_id=item['key'],
                                        feature_ids=sorted(item['features']),geometry_inputs=sorted(item['geom']),
                                        construction_inputs=sorted(item['params'])) for body,item in definitions.items()]
            result['occurrences']=[dict(occurrence_id=row['id'],body_id=row['body'],definition_id=row['definition'],
                                        parent=row['parent'],position=row['origin'],axis=row['axis'],travel=row['travel']) for row in rows]
        else:
            result['definitions']=[dict(body_id='studio-part',definition_id='studio-part',
                                        feature_ids=[f['id'] for f in design['features']],
                                        geometry_inputs=sorted(owners[design['features'][-1]['id']]),
                                        construction_inputs=sorted(values))]
            result['occurrences']=[dict(occurrence_id='studio-part',body_id='studio-part',definition_id='studio-part',
                                        parent='',position=[0,0,0],axis='fixed',travel=0)]
    except (ValueError,KeyError,TypeError,SyntaxError,ArithmeticError) as exc:
        # Old/incomplete candidates remain visible without turning a projection
        # failure into a write, a model request, or a new confirmation step.
        result['issues'].append(str(exc))
    return result


def resolve(snapshot,reference):
    if (reference.get('model_id')!=snapshot['model_id'] or not snapshot['revision']
            or reference.get('revision')!=snapshot['revision']):
        raise ValueError('模型引用已过期或属于其他项目。')
    occurrence=next((row for row in snapshot['occurrences'] if row['occurrence_id']==reference.get('occurrence_id')),None)
    if occurrence is None:raise ValueError('模型实例不存在。')
    definition=next(row for row in snapshot['definitions'] if row['definition_id']==occurrence['definition_id'])
    if reference.get('feature_id') not in definition['feature_ids']:
        raise ValueError('特征不属于所引用的实例。')
    return dict(model_id=snapshot['model_id'],revision=snapshot['revision'],**deepcopy(occurrence),feature_id=reference['feature_id'])

def reference(state,entry=None):
    if entry is None:entry=state.get('draft') or ((state.get('history') or [{}])[-1])
    design=entry.get('design') or {}
    return dict(model_id=state['id'],revision=requirement_state.revision(design) if design.get('features') else None,
                build=entry.get('build') or '',step_sha256=(entry.get('hashes') or {}).get('model.step'))

def validate(state,supplied,entry=None):
    expected=reference(state,entry)
    if not isinstance(supplied,dict) or any(key not in supplied or supplied[key]!=value for key,value in expected.items()):
        raise ValueError('模型引用已过期或与所选构建不符，请刷新后重试。')
    if 'occurrence_id' in supplied or 'feature_id' in supplied:
        return resolve(project(dict(state,draft=entry)) if entry is not None else project(state),supplied)
    return expected

def validate_edit(state,request):
    # Legacy callers retain existing project-revision and build checks.
    if 'model_reference' in request:return validate(state,request['model_reference'])
