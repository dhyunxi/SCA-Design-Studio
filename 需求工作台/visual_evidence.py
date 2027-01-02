"""V2 model-reported observations bound to actual V1 image receipts.

Traceable observations remain unverified claims, never geometric constraints.
"""
from copy import deepcopy
import math
import requirement_state

REV=1
KINDS=('explicit_dimension','visible_shape','inference','unknown')
SOURCE_FIELDS=('slot','attachment_id','source_id','source_revision','sha256','role','width','height')
GUIDE=('visual_evidence只记录本轮实际附图可追溯的观察。slot按附图顺序；region为左上原点的归一化'
       '[x0,y0,x1,y1]，范围0..1，不是CAD坐标。明确尺寸用explicit_dimension并逐字写quote；'
       '可见结构、推断、未知分别用visible_shape/inference/unknown。未知可用region=[]。'
       'parameters/features/components只填本次方案对应ID；只诊断且没有设计对象时留空，不虚构ID。'
       '没有依据就填空数组，不猜隐藏结构或精确尺寸。')


def source_key(row):
    return tuple(row.get(k) for k in ('slot','attachment_id','source_id','source_revision','sha256','role'))


def capture(rows,receipt):
    images=deepcopy(receipt.get('images') or [])
    result=dict(schema_version=REV,request_id=receipt['id'],model_binding=deepcopy(receipt.get('model_binding') or {}),
                images=images,rows=[],rejected=[],interpretation='unverified')
    if not isinstance(rows,list):
        result['rejected'].append(dict(id='',reason='invalid_observation_list'));return result
    seen=set()
    for index,row in enumerate(rows[:64]):
        reason='';key=str(row.get('id',''))[:80] if isinstance(row,dict) else ''
        source=None
        if not isinstance(row,dict) or not key or key in seen:reason='invalid_or_duplicate_id'
        elif not images:reason='no_image_in_request'
        else:
            slot=row.get('slot')
            source=next((r for r in images if type(slot) in (int,float) and math.isfinite(slot) and r.get('slot')==slot),None)
            if source is None:reason='unknown_image_slot'
            elif row.get('kind') not in KINDS:reason='invalid_kind'
            elif not isinstance(row.get('text'),str) or not row['text'].strip():reason='missing_observation'
            else:
                region=row.get('region')
                if not (region==[] and row['kind']=='unknown') and not (
                        isinstance(region,list) and len(region)==4
                        and all(type(v) in (int,float) and math.isfinite(v) and 0<=v<=1 for v in region)
                        and region[0]<region[2] and region[1]<region[3]):reason='invalid_image_region'
                elif row['kind']=='explicit_dimension' and not str(row.get('quote','')).strip():reason='missing_dimension_quote'
                elif any(not isinstance(row.get(k),list) or len(row[k])>32 or
                         any(not isinstance(v,str) or not v for v in row[k]) for k in ('parameters','features','components')):
                    reason='invalid_target_ids'
        seen.add(key)
        if reason:
            result['rejected'].append(dict(id=key,reason=reason));continue
        result['rows'].append(dict(id=key,request_id=receipt['id'],kind=row['kind'],text=row['text'][:600],
                                   quote=str(row.get('quote',''))[:300],region=deepcopy(row['region']),
                                   coordinate_system='normalized_image_top_left',
                                   source={k:source.get(k) for k in SOURCE_FIELDS},
                                   targets={k:list(dict.fromkeys(row[k])) for k in ('parameters','features','components')},
                                   interpretation='unverified'))
    if len(rows)>64:result['rejected'].append(dict(id='',reason='observation_limit'))
    return result


def assemble(calls,design,manifest=None,model_id=None):
    snapshots=[c['visual_evidence'] for c in calls if c.get('visual_evidence',{}).get('schema_version')==REV]
    if not snapshots:return None
    images=deepcopy((manifest or {}).get('images') or snapshots[-1]['images'])
    owner=model_id or (manifest or {}).get('model_id') or snapshots[-1].get('model_binding',{}).get('model_id')
    return dict(schema_version=REV,model_id=owner,model_revision=requirement_state.revision(design),images=images,
                rows=[deepcopy(r) for snap in snapshots for r in snap['rows']],
                rejected=[deepcopy(r) for snap in snapshots for r in snap['rejected']],interpretation='unverified')


def view(bundle,design,manifest=None,model_id=None):
    result=deepcopy(bundle)
    if not result or result.get('schema_version')!=REV:return dict(status='missing',interpretation='unverified',rows=[])
    current={source_key(r) for r in ((manifest.get('images') or []) if manifest is not None else result['images'])}
    stale_model=result['model_revision']!=requirement_state.revision(design)
    binding_problem=('unbound_model' if not result.get('model_id') else 'cross_model') if model_id and result.get('model_id')!=model_id else ''
    available={k:{r['id'] for r in design.get(k,[])} for k in ('parameters','features','components')}
    for row in result['rows']:
        row['status']=(binding_problem or ('stale_source' if source_key(row['source']) not in current else 'stale_model' if stale_model else
                       'unresolved_target' if any(set(ids)-available[k] for k,ids in row['targets'].items()) else 'linked_unverified')
                       )
    statuses={r['status'] for r in result['rows']}
    result['status']=(binding_problem or ('stale_source' if 'stale_source' in statuses else 'stale_model' if stale_model else
                      'unresolved_target' if 'unresolved_target' in statuses else 'incomplete' if result['rejected'] else
                      'linked_unverified' if result['rows'] else 'missing_observations'))
    # Build a read-only reverse lookup. A target link records the model's claim;
    # neither a matching ID nor a current parameter value verifies that claim.
    targets={k:{r['id']:r for r in design.get(k,[])} for k in ('parameters','features','components')}
    index={}
    for position,row in enumerate(result['rows']):
        for kind,ids in row['targets'].items():
            for target_id in ids:
                key=(kind,target_id)
                if key not in index:
                    target=targets[kind].get(target_id)
                    index[key]=dict(kind=kind,id=target_id,label=(target or {}).get('label') or target_id,
                                    present=target is not None,observations=[])
                index[key]['observations'].append(dict(row_index=position,id=row['id'],
                                                       request_id=row['request_id'],status=row['status']))
    result['target_index']=list(index.values())
    result['review_summary']=dict(
        counts={kind:sum(row['kind']==kind for row in result['rows']) for kind in KINDS},
        uncertain_rows=[i for i,row in enumerate(result['rows']) if row['kind'] in ('inference','unknown')],
        interpretation='unverified')
    result['interpretation']='unverified'
    return result


def realization(observations,snapshot,artifact=None):
    """Map claimed target IDs to construction dependencies, never to exact faces.

    artifact must be the current entry's model_state.artifact projection, not
    last_successful from an older design. This is metadata, not file validation.
    """
    result=deepcopy(observations)
    current=(artifact and artifact['revision']==snapshot.get('revision')
             and result.get('model_revision')==snapshot.get('revision')
             and result.get('model_id')==snapshot.get('model_id') and not snapshot.get('issues'))
    reference=(dict(model_id=snapshot['model_id'],revision=snapshot['revision'],build=artifact['build'],
                    step_sha256=artifact['step_sha256'],source_sha256=artifact['source_sha256']) if current else None)
    result['build_reference']=reference
    definitions=snapshot.get('definitions',[]);occurrences=snapshot.get('occurrences',[])
    for target in result.get('target_index',[]):
        kind,key=target['kind'],target['id']
        if kind=='components':
            placed=[row for row in occurrences if row['occurrence_id']==key]
            chosen=[row for row in definitions if row['definition_id'] in {p['definition_id'] for p in placed}]
        else:
            chosen=[row for row in definitions if key in (row['feature_ids'] if kind=='features' else
                    row.get('geometry_inputs',[])+row.get('construction_inputs',[]))]
            placed=[row for row in occurrences if row['definition_id'] in {d['definition_id'] for d in chosen}]
        stale=(result.get('model_id')!=snapshot.get('model_id') or result.get('model_revision')!=snapshot.get('revision')
               or any(ref['status']!='linked_unverified' for ref in target['observations']))
        status=('stale_evidence' if stale else 'unresolved_geometry' if not chosen or snapshot.get('issues') else
                'recorded_build' if reference else 'not_built')
        target['geometry']=dict(status=status,definition_ids=[r['definition_id'] for r in chosen],
                                occurrence_ids=[r['occurrence_id'] for r in placed],
                                interpretation='unverified',scope='construction_dependency_not_face_identity')
    return result


def latest_manifest(state):
    for row in reversed(state.get('turns',[])):
        if (row.get('visual_input') or {}).get('images'):return row['visual_input']
    active=state.get('draft') or (state.get('history') or [{}])[-1]
    for row in reversed((active or {}).get('requests',[])):
        if (row.get('visual_input') or {}).get('images'):return row['visual_input']
    return None
