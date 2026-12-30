"""Versioned functional intent, separate from authoritative locks and commitments.

Standard library only. Model notes never supply confirmation or verification states.
Geometry observations may support a goal, but never certify its physical purpose.
"""
from copy import deepcopy
import hashlib
import json
import re

REV = 1
MAX_NOTES = 48
GUIDE = """功能与约束记录：先按进入、使用、调整、固定、取出等动作检查必要功能，再关联部件、参数和检查。function_notes 每项只描述一个功能或条件，id 沿用已有记录；parts 填实例或最终实体ID，parameters 填参数ID，checks 填 probe 的label或 metric/x 等。尚无实现时这些数组留空，不捏造。
origin=request/reference 仅用于原话或文字资料明确写出的内容，text 用逐字摘录，quote 必须包含 text 并能在对应原文找到；从用途推导的功能、图中估算及实现建议使用 assumption。source 只说明依据，不表示确认或通过。superseded记录仅作历史，不得恢复为当前要求。缺少独立验证的用途保持未验证，不承诺锁紧、承载、舒适性或寿命。
requirement_context 是项目已记录的功能、当前约束索引及待考虑的动作；assumption_hints 仅为待判断建议，用户明确范围优先。普通可撤销尺寸可暂定，关键接口数据明确未提供或硬条件冲突时先问。不得因本轮没有提及而删除旧功能。用户明确取消旧功能时，用function_updates填旧id和本轮撤销原话quote，新功能另列function_notes；不能引用历史或资料替用户撤销。数值锁定与protections/decisions仍是唯一权威，不能通过功能文字绕过。"""


def identity(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                    separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def words(text):
    # Repeated UI questions are not new user instructions.
    return re.sub(r'(?ms)^问题 \d+　.*?^我的回答　', '', text or '').strip()


def revision(design):
    keys = ('parameters', 'features', 'components', 'checks', 'probes', 'part_tests',
            'retained', 'base_parts', 'interface_policy', 'joinery')
    return identity({k: design.get(k) for k in keys})


def previous(ctx):
    return next((ctx[k] for k in ('pending', 'proposal_before_question', 'confirmed')
                 if isinstance(ctx.get(k), dict) and ctx[k].get('features')), {})


def sources(ctx):
    rows = []
    brief = ctx.get('open_brief') or {}
    for origin, text in [('request', words(ctx.get('request', ''))),
                         ('reference', ctx.get('document', '')),
                         ('request', words(brief.get('request', ''))),
                         ('reference', brief.get('documents', '')),
                         *[('request', words(t)) for t in brief.get('answers', [])]]:
        if isinstance(text, str) and text:
            rows.append(dict(id=origin + ':' + identity(text), origin=origin, text=text))
    return rows


def assumption_hints(ctx):
    text = words(ctx.get('request', ''))
    if re.search(r'(?:只|仅).{0,8}(?:外观|外形|轮廓)|不(?:考虑|需要).{0,4}(?:功能|机构)', text):
        return []
    patterns = [
        ('adjust_angle', r'(?:角度.{0,4}(?:能调|可调)|(?:调节|调整|可调).{0,4}角度)',
         '考虑角度调整，以及调整后保持所选位置的方式。'),
        ('remove', r'可拆|可更换|可取出|抽出',
         '考虑进入、工作定位、解除和取出的路径及必要空间。'),
    ]
    hints = []
    for key, pattern, text_hint in patterns:
        for hit in re.finditer(pattern, text):
            prefix = re.split(r'[。；;，,\n]', text[:hit.start()])[-1][-12:]
            if re.search(r'不要|无需|不用|不必|不需要|不能|禁止', prefix):
                continue
            hints.append(dict(id=key, origin='assumption', text=text_hint,
                              evidence=hit.group(), verification='unverified'))
            break
    return hints


def missing_fact(ctx):
    """Only explicitly withheld interface facts; never invent a questionnaire."""
    if ctx.get('mode') == 'diagnose' or ctx.get('goal') not in ('model', 'modify', 'trial', 'auto'):
        return None
    text = words(ctx.get('request', ''))
    for clause in re.split(r'[。；;\n]', text):
        missing = re.search(r'尚未给出|尚未提供|还未给出|还没给出|未提供|还没提供|尚不清楚', clause)
        if not missing:
            continue
        before = clause[max(0, missing.start() - 90):missing.start()]
        hits = list(re.finditer(r'(?:[XYZxyz][向轴]?)?孔距|孔位|(?:安装|外部|装配)接口(?:尺寸|规格|基准)?|安装尺寸|安装基准', before))
        if not hits:
            continue
        specific = [h for h in hits if '孔距' in h.group() or '孔位' in h.group()]
        subject = (specific or hits)[-1].group()
        return dict(subject=subject, quote=clause.strip(),
                    question='请补充' + subject + '的具体数值、单位或对应接口资料。')
    return None


def clarification(ctx, design=None):
    fact = missing_fact(ctx)
    if not fact and ctx.get('mode') != 'diagnose' and ctx.get('goal') in ('model', 'modify', 'trial', 'auto'):
        from commitments import conflicts, extract
        candidate = deepcopy(design if design is not None else previous(ctx))
        rules = deepcopy(ctx.get('protections') or {})
        if candidate.get('parameters'):
            extract(candidate, words(ctx.get('request', '')), rules, 'requirement_preview')
        conflict = conflicts(rules)
        if conflict:
            first = conflict[0]
            fact = dict(subject=first['label'], category='scope',
                        question='关于' + first['label'] + '的已明确条件互相冲突：' +
                                 '；'.join(first['texts'])[:350] + '。请明确要保留或更改哪项条件。')
    if not fact:
        return None
    return dict(title=(previous(ctx).get('title') or '待补充的设计'), summary='需要先补充关键接口资料，再继续建模。',
                intent='revise', next_step='build', requirements=[], assumptions=[],
                questions=[fact['question']], clarifications=[dict(category=fact.get('category', 'fact'), needed_for='geometry',
                    priority='user', subject=fact['subject'], reason=('已明确条件没有共同可行范围，需先确定采用的要求。'
                        if fact.get('category') == 'scope' else '这项接口数据明确尚未提供，不能按估算交付。'),
                    choices=[], suggested='', effects=[])],
                parameters=[], limits=[], features=[], components=[], retained=[], strategies=[],
                probes=[], updates=[], checks=[], function_notes=[])


def links(design):
    return dict(parts={r['id'] for r in design.get('components', [])} |
                      {r['id'] for r in design.get('features', [])},
                parameters={r['id'] for r in design.get('parameters', [])},
                checks={'metric/' + r['metric'] for r in design.get('checks', [])} |
                       {r['label'] for r in design.get('probes', [])} |
                       {r['test']['label'] for r in design.get('part_tests', []) if r.get('test', {}).get('label')})


def normalize_note(note, available_sources):
    text = note.get('text', '').strip()[:500]
    if not text:
        return None
    origin = note.get('origin', 'assumption')
    quote = note.get('quote', '').strip()[:1000]
    source = next((s for s in available_sources if s['origin'] == origin and
                   quote and text in quote and quote in s['text']), None)
    basis = source or next((s for s in available_sources if quote and quote in s['text']), None)
    key = note.get('id', '')
    if not re.fullmatch(r'[a-z][a-z0-9_]{0,55}', key):
        key = 'function_' + identity(text)[:16]
    row = dict(id=key, text=text, status='active', origin=origin if source else 'assumption',
               source=dict(id=basis['id'], quote=quote) if basis else {},
               attribution='literal_excerpt' if source else 'inferred_or_unconfirmed')
    for field in ('parts', 'parameters', 'checks'):
        raw = note.get(field, [])
        row[field] = list(dict.fromkeys(v for v in raw if isinstance(v, str) and 0 < len(v) <= 120))[:24] if isinstance(raw, list) else []
    return row


def changes(before, after):
    def changed(field):
        left = {p['id']: p for p in before.get(field, [])}
        right = {p['id']: p for p in after.get(field, [])}
        return sorted(k for k in left.keys() | right.keys() if left.get(k) != right.get(k))
    return dict(parameters=changed('parameters'), parts=changed('components'), features=changed('features'),
                checks_changed=before.get('checks') != after.get('checks') or before.get('probes') != after.get('probes'))


def withdrawals(updates, rows, request, live_texts):
    rejected = []
    def terms(text):
        tokens = set(re.findall(r'[a-z_][a-z_0-9]{2,}', text.lower()))
        for block in re.findall(r'[\u3400-\u9fff]+', text):
            tokens.update(block[i:i+2] for i in range(len(block)-1))
        return tokens - {'需要', '不需', '取消', '是否', '功能', '要求', '保留', '其他'}
    for update in updates if isinstance(updates, list) else []:
        if not isinstance(update, dict):
            continue
        row = next((r for r in rows if r['id'] == update.get('id')), None)
        quote = update.get('quote', '')
        clauses = [c for c in re.split(r'(?<=[。；;！？!?\n])', request) if quote and quote in c]
        authorized = any(re.search(r'撤销|取消|作废|不再需要|不需要', c) and not re.search(
            r'如果|假如|是否|例如|比如|吗|[?？]|不要(?:撤销|取消)|无需(?:撤销|取消)|不(?:需要|用|必)(?:撤销|取消)', c) for c in clauses)
        if not row or not authorized or row['text'] in live_texts or not terms(row['text']) & terms(quote):
            rejected.append(dict(id=update.get('id'), reason='未找到有对象对应的本轮明确撤销，或该条件仍受数值约束保护。'))
            continue
        row.update(status='superseded', withdrawal=dict(quote=quote, source='current_request'))
    return rejected


def sync(design, ctx=None, rules=None):
    """Keep old intents if omitted; current authority remains locks/decisions/rules.

    A conflicting model note cannot silently replace a prior literal requirement.
    Numeric replacements are handled by commitments, not by model note IDs.
    """
    ctx = ctx or {}
    prior_design = previous(ctx)
    stored = design.get('requirement_state') or prior_design.get('requirement_state') or {}
    rows = deepcopy(stored.get('functions', []))
    available_sources = sources(ctx)
    proposed = design.pop('function_notes', [])
    updates = design.pop('function_updates', [])
    if not isinstance(proposed, list):
        proposed = []
    fallback = [dict(text=t, origin='request', quote=t) for t in design.get('requirements', []) if isinstance(t, str)]
    fallback += [dict(text=t, origin='assumption') for t in design.get('assumptions', []) if isinstance(t, str)]
    inferred = [dict(id='use_' + h['id'], text=h['text'], origin='assumption', quote=h['evidence'])
                for h in assumption_hints(ctx)]
    for raw in proposed + inferred + fallback:
        if not isinstance(raw, dict):
            continue
        row = normalize_note(raw, available_sources)
        if not row:
            continue
        old = next((r for r in rows if r['id'] == row['id'] or r['text'] == row['text']), None)
        if old and old['text'] != row['text']:
            # Keep both versions visible. Model-chosen IDs grant no overwrite authority.
            row['id'] = 'function_' + identity(row['text'])[:16]
            old = next((r for r in rows if r['id'] == row['id']), None)
        if old:
            if row['origin'] == 'assumption' and old['origin'] != 'assumption':
                row.update(origin=old['origin'], source=old['source'], attribution=old['attribution'])
            row['id'] = old['id']
            if old.get('status') == 'superseded' and not (
                row['origin'] == 'request' and row['text'] in words(ctx.get('request', ''))
            ):
                row.update(status='superseded', withdrawal=deepcopy(old.get('withdrawal', {})))
            for field in ('parts', 'parameters', 'checks'):
                if not row[field]:
                    row[field] = old.get(field, [])
            if all(row.get(k) == old.get(k) for k in row):
                continue
            rows[rows.index(old)] = row
        elif len(rows) < MAX_NOTES:
            rows.append(row)
        else:
            raise ValueError('功能与假设记录已达48项，请明确整理范围后继续，不能静默丢弃原要求。')
    authority = rules if rules is not None else ctx.get('protections')
    retired = (authority.get('retired_obligations', []) if authority is not None
               else stored.get('retired_constraints', []))
    live_texts = {r['text'] for r in (authority or {}).get('obligations', [])}
    for row in rows:
        archived = next((r for r in retired if r.get('text') == row['text']), None)
        if archived and row['text'] not in live_texts:
            row.update(status='superseded', withdrawal=deepcopy(archived.get('withdrawal', {})))
        # Literal functional withdrawals only. Ambiguous paraphrases remain visible;
        # numeric/confirmed bounds still require the commitments/decision path.
        if row['text'] in live_texts:
            continue
        for clause in re.split(r'(?<=[。；;！？!?\n])|[，,]', words(ctx.get('request', ''))):
            if row['text'] not in clause:
                continue
            if re.search(r'如果|假如|是否|例如|比如|吗|[?？]|不要(?:撤销|取消)|无需(?:撤销|取消)|不(?:需要|用|必)(?:撤销|取消)', clause):
                continue
            outside = clause.replace(row['text'], '', 1)
            if re.search(r'撤销|取消|作废|不再需要|不需要|不要', outside):
                row.update(status='superseded', withdrawal=dict(quote=clause.strip(), source='current_request'))
    rejected = withdrawals(updates, rows, words(ctx.get('request', '')), live_texts)
    current = revision(design)
    known = links(design)
    for row in rows:
        row['unresolved_links'] = {k: [v for v in row.get(k, []) if v not in known[k]]
                                   for k in known if any(v not in known[k] for v in row.get(k, []))}
        evidence = row.get('verification') or {}
        if evidence.get('revision') != current:
            was_observed = bool(evidence.get('geometry_checks')) or evidence.get('state') == 'stale'
            row['verification'] = dict(state='stale' if was_observed else 'unverified', revision=current,
                                       geometry_checks=[], reason='用途尚未独立验证；模型变化时旧几何证据失效。')
        # Even a current measured region never verifies a whole functional goal.
        elif evidence.get('state') != 'stale':
            evidence['state'] = 'unverified'
    constraints = ([dict(id=r['id'], origin=r['origin'], key=r.get('binding', {}).get('key', ''))
                    for r in authority.get('obligations', [])] if authority is not None
                   else deepcopy(stored.get('constraints', [])))
    state = dict(schema=REV, revision=current, functions=rows,
                 impact=changes(prior_design, design) if prior_design else stored.get('impact', {}),
                 constraints=constraints, retired_constraints=deepcopy(retired),
                 rejected_updates=rejected or stored.get('rejected_updates', []))
    design['requirement_state'] = state
    return design


def context(ctx):
    base = deepcopy(previous(ctx))
    if base:
        sync(base, rules=ctx.get('protections'))
    rows = base.get('requirement_state', {}).get('functions', [])
    return dict(functions=[r for r in rows if r.get('status', 'active') == 'active'],
                superseded_functions=[r for r in rows if r.get('status') == 'superseded'],
                impact=base.get('requirement_state', {}).get('impact', {}),
                rejected_updates=base.get('requirement_state', {}).get('rejected_updates', []),
                assumption_hints=assumption_hints(ctx), missing_fact=missing_fact(ctx),
                authority='locked、protections和有效decisions保持权威；功能记录不新增数值硬条件。')


def observe(design, report, build, hashes):
    """Only the trusted caller passes readback reports; model replies cannot do this."""
    sync(design)
    if not build or not hashes.get('model.step') or report.get('sha256') != hashes['model.step']:
        return
    measured = {}
    for group in ('required', 'suggested'):
        for row in (report.get('criteria', {}).get(group) or {}).get('rows', []):
            if row.get('label') and row.get('state') in ('pass', 'fail', 'unknown', 'pending'):
                measured[row['label']] = row['state']
    for row in (report.get('assembly') or {}).get('part_tests', []):
        if row.get('label') and row.get('state'):
            measured[row['label']] = row['state']
    for metric, expected in report.get('expected', {}).items():
        actual = report.get('actual', {}).get(metric)
        if metric in ('x', 'y', 'z') and type(actual) in (int, float) and type(expected) in (int, float):
            measured['metric/' + metric] = 'pass' if abs(actual - expected) <= .05 else 'fail'
    for note in design['requirement_state']['functions']:
        note['verification'] = dict(state='unverified', revision=revision(design), build=build,
            step_sha256=hashes['model.step'], geometry_checks=[dict(check=k, state=measured[k])
                for k in note.get('checks', []) if k in measured],
            reason='仅列当前版本的关联几何检查，不认证功能、强度或真实使用效果。')
