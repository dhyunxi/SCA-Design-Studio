"""Historical designs live with the conversation, independently of the active draft.

The index is written with project.json under the project lock. A preview stores
the recipe and its constraints, never a renderer, a STEP or a verified verdict.
"""
from copy import deepcopy
from hashlib import sha256
import json

import foresight
import geometry
import memory
import timeline
from geometry import demand


def complete(d):
    return bool(d and d.get('features') and not d.get('questions'))


def snapshot(a, decisions=()):
    if not a or not complete(a.get('design')):
        return None
    # Do not carry over the old workspace's file references to a new project.
    notes = [{k: v for k, v in note.items() if k not in ('source', 'source_info', 'excerpt')}
             for note in decisions]
    from design_kit import trial_view
    return dict(design=trial_view.shown(a), locks=a.get('locks') or {}, rules=a.get('rules') or {},
                preserve=a.get('preserve') or [], decisions=notes)


def fingerprint(recipe):
    return sha256(json.dumps(recipe, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()


def remember(book, recipe, row=None, *, at='', kind='proposal', number=None, submitted=None):
    if not recipe:
        return
    row = row or {}
    key = fingerprint(recipe)
    item = book.get(key)
    if not item:
        item = dict(recipe=deepcopy(recipe), kind=kind, rounds=[], at=row.get('at') or at)
    else:
        item = dict(item)
    if row.get('id') and row['id'] not in item['rounds']:
        item['rounds'] = item['rounds'] + [row['id']]
    if submitted:
        item['submitted'] = submitted
    if number:
        item.update(number=number, kind='saved')
    elif kind == 'built' and not item.get('number'):
        item['kind'] = 'built'
    if row.get('request') and not item.get('request'):
        item['request'] = row['request'][:180]
    book[key] = item


def same_proposal(row, d):
    return (row.get('status') == 'proposal' and row.get('title') == d['title']
            and row.get('parameters') == len(d.get('parameters', []))
            and row.get('tools') == [dict(id=f['id'], label=f['label']) for f in d['features']]
            and row.get('answer') in (d.get('summary', ''), d.get('summary', '')[:4200]))


def before_manual(recipe, row, build):
    """Reverse only a directly adjacent, fully logged manual edit of this exact build."""
    d = recipe['design']
    if not build.get('edits') or build.get('tools') != [
            dict(id=f['id'], label=f['label'], expr=f['expr']) for f in d['features']]:
        return
    prior = deepcopy(recipe)
    d = prior['design']
    parameters = {p['id']: p for p in d['parameters']}
    for edit in build['edits']:
        p = parameters.get(edit.get('id'))
        if not p or p['value'] != edit.get('value') or type(edit.get('old')) not in (float, int):
            return
        p.update(value=edit['old'], origin='inherited', evidence='按当时的手调记录还原')
    d['summary'] = d.pop('initial_summary', '')
    d.pop('manual_override', None)
    if same_proposal(row, d):
        return prior


def legacy(s):
    """Project the surviving evidence of a pre-1.8 project without writing on read."""
    rows, book = s.get('dialogue', []), {}
    draft = s.get('draft') or {}
    origin = (s.get('trial_origin') or {}).get('draft') or {}
    prior = draft.get('before_question')
    candidates = [*s['history'], origin]
    if prior and not complete(origin.get('design')):
        candidates.append(dict(design=prior, locks=draft.get('locks'), rules=draft.get('rules')))
    candidates.append(draft)
    for a in candidates:
        recipe = snapshot(a, a.get('decisions', memory.active(s)))
        if not recipe:
            continue
        d, build, n = recipe['design'], a.get('build'), a.get('number')
        matches = [i for i, row in enumerate(rows) if build and row.get('build') == build]
        # A build id uniquely binds its save, its edit log and the immediately preceding proposal.
        for i in matches:
            row = rows[i]
            if i and row.get('op') == 'build' and row.get('edits'):
                original = before_manual(recipe, rows[i-1], row)
                remember(book, original, rows[i-1], kind='restored')
            if i and row.get('op') == 'build' and not row.get('edits') and same_proposal(rows[i-1], d):
                remember(book, recipe, rows[i-1])
            remember(book, recipe, row, number=n, kind='built')
        if not matches:
            hits = [row for row in rows if same_proposal(row, d)]
            remember(book, recipe, hits[-1] if len(hits) == 1 else None,
                     at=a.get('at') or s['modified'], number=n)
    if complete(prior) and complete(origin.get('design')):
        # A follow-up question can retain the exact edited design independently
        # of the trial's return point. Keep both if their shapes actually differ.
        params = {p['id']: p['value'] for p in prior.get('parameters', [])}
        initial = {p['id']: p['value'] for p in origin['design'].get('parameters', [])}
        if params != initial or prior['features'] != origin['design']['features'] or prior.get('components') != origin['design'].get('components'):
            match = None
            for row in rows:
                changes = ((row.get('context') or {}).get('on_canvas') or {}).get('changes')
                if changes and {**initial, **{e['id']: e['value'] for e in changes}} == params:
                    match = row
                    break
            remember(book, snapshot(dict(draft, design=prior), memory.active(s)),
                     at=(match or {}).get('at') or draft.get('at'), kind='manual',
                     submitted=(match or {}).get('id'))
    # A failed verification can still have an exact sequence of manual inputs.
    # Never interpret old scripts or extrapolate across an intervening proposal.
    for item in list(book.values()):
        if item['kind'] != 'proposal' or len(item['rounds']) != 1:
            continue
        pos = next((i for i,r in enumerate(rows) if r.get('id') == item['rounds'][0]), -1)
        if pos < 0:
            continue
        recipe = item['recipe']
        for row in rows[pos+1:]:
            if row.get('op') != 'build' or row.get('status') != 'failed':
                break
            d = recipe['design']
            if row.get('tools') != [dict(id=f['id'],label=f['label'],expr=f['expr']) for f in d['features']]:
                break
            edits = row.get('edits')
            if not edits:
                continue
            previous = {p['id']: p['value'] for p in d['parameters']}
            if not all(e.get('id') in previous and previous[e['id']] == e.get('old') for e in edits):
                break
            try:
                recipe = dict(recipe, design=adjusted(recipe, {e['id']: e['value'] for e in edits}))
            except (ValueError, KeyError, TypeError):
                break
            remember(book, recipe, row, kind='restored')
    return book


def archive(s):
    return s['preview_book'] if 'preview_book' in s else legacy(s)


def capture(s, payload, active):
    # Preserve attachments even after discarding a draft wipes the pending turns.
    if payload['turns'] is not s['turns'] or payload.get('attachments') is not s.get('attachments'):
        sources = {f['id']: f for f in memory.sources(s)[::-1]}
        sources.update({f['id']: f for f in memory.sources(payload)[::-1]})
        if sources:
            payload['attachments'] = list(sources.values())
    new_row = len(payload.get('dialogue', [])) > len(s.get('dialogue', []))
    pending = payload.get('pending_action')
    started = pending and pending is not s.get('pending_action')
    if 'preview_book' in s and not (new_row or started or payload.get('draft') is not s.get('draft')):
        return
    book = dict(archive(s))
    if started:
        changes = ((pending.get('context') or {}).get('on_canvas') or {}).get('changes')
        a = timeline.current(s)
        if changes and complete(a.get('design')):
            recipe = snapshot(a, memory.active(s))
            recipe['design'] = adjusted(recipe, {c['id']: c['value'] for c in changes})
            remember(book, recipe, at=pending['at'], kind='manual', submitted=pending.get('id'))
    if payload['stage'] not in active:
        row = payload['dialogue'][-1] if new_row else {}
        a = timeline.current(payload)
        status = row.get('status')
        if status in ('proposal', 'saved', 'built', 'blocked') or row.get('op') == 'restore':
            remember(book, snapshot(a, a.get('decisions', memory.active(payload))), row,
                     kind='built' if status in ('built', 'blocked') else 'proposal', number=a.get('number'))
        elif payload.get('draft') is not s.get('draft') and complete(a.get('design')):
            # A failed build may still have a real, editable preview.
            if a.get('design') != timeline.current(s).get('design') or row.get('op') == 'build':
                remember(book, snapshot(a, memory.active(payload)), row if row.get('op')=='build' else None,
                         at=a.get('at') or payload['modified'],kind='manual' if row.get('edits') else 'proposal')
    payload['preview_book'] = book


def listing(s):
    items = []
    current = timeline.current(s)
    book = archive(s)
    values = {}
    # Expose a single distinguishing dimension for visually similar, equally named models.
    for item in book.values():
        d = item['recipe']['design']
        for p in d.get('parameters', []):
            values.setdefault((d['title'], p['id'], p['unit']), set()).add(p['value'])
    previous_ids = None
    for key, item in book.items():
        recipe = item['recipe']
        d = recipe['design']
        matches = (recipe['locks'] == s['locks'] and recipe['rules'] == (current.get('rules') or {})
                   and recipe['preserve'] == (current.get('preserve') or []))
        detail = ''
        for p in d.get('parameters', []):
            if len(values[(d['title'], p['id'], p['unit'])]) > 1:
                detail = f"{p['label']} {p['value']:g}" + ('' if p['unit']=='°' else ' ') + p['unit']
                break
        items.append(dict(key=key, title=d['title'], at=item['at'], rounds=item['rounds'],
                          detail=detail, submitted=item.get('submitted'),
                          kind=item['kind'], number=item.get('number'), request=item.get('request', ''),
                          current=d == current.get('design'), matches=matches, parameters=len(d.get('parameters', []))))
        # Initial focus only. Use the actual mesh for actions and coordinates.
        ids = [c['id'] for c in d.get('components', [])]
        if previous_ids:
            added = [k for k in ids if k not in previous_ids]
            if added:
                items[-1]['added_components'] = added
        previous_ids = set(ids)
    return items


def lookup(s, key):
    book = archive(s)
    demand(isinstance(key, str) and key in book, '这份预览不在本对话中，请重新打开文件。')
    recipe = book[key]['recipe']
    demand(fingerprint(recipe) == key, '这份预览的记录不完整，无法按原参数打开。')
    return recipe


def replay(s, key, controls=False):
    recipe = lookup(s, key)
    draft = {k: recipe[k] for k in ('design', 'rules', 'locks', 'preserve')}
    draft.update(build='', report=None, mode='revise')
    # Revision is local to this immutable recipe. New chat activity cannot invalidate it.
    result = dict(id=s['id'], revision=0, previewKey=key, stage='proposed', title=draft['design']['title'],
                  draft=draft, locks=draft['locks'], effective_rules=draft['rules'],
                  history=[], dialogue=[], turns=[], error='', job='', sources=[])
    if controls:
        result['controls'] = foresight.controls(draft['design'], draft['rules'])
        graph = {}
        try:
            geometry.compile_design(deepcopy(draft['design']), graph)
        except ValueError:
            graph = {}
        draft['graph'] = graph
    return result


def adjusted(recipe, values):
    d = foresight.with_edits(recipe['design'], values, recipe['locks'])
    edits = []
    for p, old in zip(d['parameters'], recipe['design']['parameters']):
        if p['value'] != old['value']:
            edits.append(f"{p['label']} {p['value']:g} {p['unit']}")
            p.update(origin='manual', evidence='从预览手调，原值 '+str(old['value']))
            p.pop('prior_origin', None)
    if edits:
        d.setdefault('initial_summary', d.get('summary', ''))
        d['summary'] = '已调整' + '、'.join(edits) + '。其余尺寸沿用这版模型。'
        d['manual_override'] = {p['id']: p['value'] for p in d['parameters']}
    return d


def fork(s, key, values):
    import workflow as wf
    import conversations
    recipe = lookup(s, key)
    d = adjusted(recipe, values)
    wf.check_locks(d, recipe['locks'], recipe['rules'])
    graph = wf.preflight(d, recipe['rules'])
    draft = wf.entry(d, recipe['locks'], recipe['rules'])
    draft.update(graph=graph, preserve=deepcopy(recipe['preserve']))
    title = d['title']
    row = dict(op='fork', status='proposal', id=timeline.token(), at=timeline.now(),
               source_project=s['id'], source_preview=key)
    timeline.solution(row, d)
    board = conversations.read_index()
    group = board['threads'].get(s['id'], {}).get('group', conversations.HOME)
    obj = conversations.new(group)
    obj.update(title=title+' · 副本', draft=draft, stage='proposed', locks=deepcopy(recipe['locks']),
               decisions=deepcopy(recipe['decisions']), dialogue=[row])
    return dict(id=obj.s['id'], group=group)

