"""Local conversation names and workspaces. Called under workflow.GUARD.

This index never writes the design, its revisions, or the model's memory.
Moving a conversation only changes its workspace ID.
"""
import re

import workflow as wf
from pathlib import Path
from design_kit import local_work
from geometry import demand

HOME = 'home'


def empty():
    return dict(groups={HOME: '我的设计'}, threads={}, folders={})


def read_index():
    path = wf.ROOT/'workspaces.json'
    if not path.is_file():
        return empty()
    board = wf.read(path)
    groups = board['groups']
    if not isinstance(groups, dict) or HOME not in groups or not isinstance(board['threads'], dict):
        raise ValueError('无法读取工作区目录。')
    for k, name in groups.items():
        if (k != HOME and not re.fullmatch('[0-9a-f]{32}', k)) or not isinstance(name, str):
            raise ValueError('工作区记录无效。')
    for entry in board['threads'].values():
        if not isinstance(entry, dict) or entry.get('group', HOME) not in groups or not isinstance(entry.get('alias', ''), str):
            raise ValueError('对话分组记录无效。')
    paths=board.setdefault('folders',{})
    demand(isinstance(paths,dict) and all(k in groups and isinstance(v,str) for k,v in paths.items()),'工作区路径记录无效。')
    return board


def compact(text):
    return ' '.join((text or '').split())


def opening(s):
    # Very early projects recorded turns with each version. Their synthesized
    # timeline only has the last request of that version.
    timeline = s.get('dialogue', [])
    if not timeline or timeline[0].get('op') == 'legacy':
        batches = [v.get('requests', []) for v in s.get('history', [])]
        for batch in [*batches, s.get('turns', [])]:
            for turn in batch:
                message = compact(turn.get('request'))
                if message and message not in ('手动改参', '按当前参数试调', '采用当前试调为待保存候选'):
                    return message
    for row in [*timeline, s.get('pending_action') or {}]:
        if row.get('op') not in ('generate', 'plan', 'legacy', 'sample') or row.get('repair'):
            continue
        message = compact(row.get('request'))
        if message:
            return message
        for source in row.get('sources') or []:
            if source.get('name'):
                return compact(source['name'])
    return ''


def summary(s, board):
    pref = board['threads'].get(s['id'], {})
    first = opening(s)
    name = compact(s.get('title'))
    design = name if name != '新设计' else ''
    fallback = first or design or '新对话'
    return dict(id=s['id'], group=pref.get('group', HOME), pinned=bool(pref.get('pinned')),
                archived=bool(pref.get('archived')), custom=bool(pref.get('alias')),
                title=pref.get('alias') or fallback[:120], first=first[:300], design=design,
                stage=s['stage'], modified=s['modified'], revision=s['revision'],
                versions=len(s['history']))


def listing(board=None):
    warning = ''
    if board is None:
        try:
            board = read_index()
        except (OSError, ValueError, KeyError, TypeError):
            # The projects are still usable. An unreadable index is never overwritten.
            board = empty()
            warning = '暂时无法读取工作区分组，已列出全部对话。'
    items = [summary(p.s, board) for p in wf.projects.values()]
    items.sort(key=lambda x: x['modified'], reverse=True)
    groups = [dict(id=k, name=name, directory=str(local_work.folder(board,k))) for k, name in reversed(board['groups'].items())]
    return dict(groups=groups, items=items, warning=warning)


def search(query):
    """Return one visible excerpt per matching conversation, preferring user messages."""
    demand(isinstance(query, str) and 0 < len(query) <= 180, '请缩短搜索词。')
    word = query.strip().lower()
    results = {}
    if not word:
        return results
    for key, project in wf.projects.items():
        rows = project.s.get('dialogue', [])
        # Prefer the user's own phrasing over a form that repeats our question.
        direct = sorted(reversed(rows), key=lambda r: bool(r.get('answer_to') and '我的回答' in (r.get('request') or '')))
        for field, candidates in (('request', direct), ('answer', reversed(rows)), ('notes', reversed(rows))):
            for row in candidates:
                if field == 'notes':
                    text = next((n['text'] for n in row.get('notes', []) if word in n.get('text', '').lower()), '')
                else:
                    if row.get('op') not in ('generate', 'plan', 'legacy', 'sample') or row.get('automatic'):
                        continue
                    text = row.get(field) or ''
                pos = text.lower().find(word)
                if pos < 0:
                    continue
                start, end = max(0, pos-6), pos+len(word)+24
                excerpt = ('…' if start else '') + text[start:end] + ('…' if end < len(text) else '')
                results[key] = dict(round=row.get('id'), field=field, excerpt=excerpt)
                break
            if key in results:
                break
    return results


def name_for(b, limit):
    demand(isinstance(b.get('name'), str), '请填写名称。')
    name = compact(b['name'])
    demand(0 < len(name) <= limit, f'名称请填 1 到 {limit} 个字。')
    return name


def change(b):
    board = read_index()
    groups, threads = board['groups'], board['threads']
    op, key, group = b.get('op'), b.get('id'), b.get('group', HOME)
    demand(group in groups, '工作区已变更，请重新选择。')
    if op in ('folder','create') and (b.get('directory') or op=='folder'):
        path=Path(str(b.get('directory','')).strip().strip('"'))
        demand(path.is_absolute() and not str(path).startswith('\\\\') and path.is_dir(),'请选择本机上已有的文件夹。')
        path=local_work.check_folder(path)
        demand(all(local_work.folder(board,k).resolve()!=path for k in groups if op=='create' or k!=group),'这个文件夹已有工作区。')
        local_work.safe(path,'参考资料').mkdir(exist_ok=True)
    if op=='folder':
        demand(all(p.s['stage'] not in wf.ACTIVE for p in wf.projects.values()
                   if threads.get(p.s['id'],{}).get('group',HOME)==group),'工作区中有任务尚未结束，请完成后再切换文件夹。')
        board['folders'][group]=str(path)
    elif op in ('create', 'renameGroup'):
        name = name_for(b, 40)
        demand(all(n.casefold() != name.casefold() or (op == 'renameGroup' and k == group)
                   for k, n in groups.items()), '已有同名工作区，请换个名字。')
        if op == 'create':
            group = wf.uid()
            if key:
                demand(key in wf.projects, '找不到这条对话。')
                threads.setdefault(key, {})['group'] = group
        groups[group] = name
        if op=='create':
            if b.get('directory'):board['folders'][group]=str(path)
            root=local_work.check_folder(local_work.folder(board,group))
            local_work.safe(root,'参考资料').mkdir(exist_ok=True)
    elif op == 'dissolve':
        demand(group != HOME, '请保留默认工作区。')
        for item in threads.values():
            if item.get('group') == group:
                item.pop('group')
        del groups[group]
        board['folders'].pop(group,None)
        group = HOME
    else:
        demand(key in wf.projects, '找不到这条对话。')
        item = threads.setdefault(key, {})
        if op == 'rename':
            item['alias'] = name_for(b, 120)
        elif op == 'reset':
            item.pop('alias', None)
        elif op == 'move':
            item['group'] = group
        elif op in ('pinned', 'archived'):
            demand(type(b.get('value')) is bool, '请选择操作。')
            if op == 'archived' and b['value']:
                demand(wf.projects[key].s['stage'] not in wf.ACTIVE, '请等本轮完成后再归档。')
            item[op] = b['value']
        else:
            raise ValueError('无法识别这项对话操作。')
    wf.write(wf.ROOT/'workspaces.json', board)
    return dict(listing(board), target=group)


def open_local(b):
    import os
    board=read_index()
    group=b.get('group',HOME)
    target=b.get('target')
    demand(group in board['groups'],'工作区已切换，请重试。')
    demand(target in ('workspace','refs','project','run','delivery'),'请选择一个项目文件夹。')
    if target in ('workspace','refs'):
        base=local_work.check_folder(local_work.folder(board,group))
        refs=local_work.safe(base,'参考资料')
        refs.mkdir(exist_ok=True)
        folder=base if target=='workspace' else refs
    else:
        project=wf.projects.get(b.get('id'))
        demand(project and board['threads'].get(project.s['id'],{}).get('group',HOME)==group,'请在当前对话打开文件。')
        _,root=local_work.home_for(board,project.s['id'])
        folder=root
        current=wf.current(project.s) or {}
        if target=='run':
            code=project.s.get('latest_local_run') or (current.get('trace') or {}).get('local_run','')
            demand(re.fullmatch('[0-9a-f]{32}',code),'当前会话还没有本地运行记录。')
            folder=local_work.safe(root,'runs/'+code)
        elif current.get('build') and (current.get('receipt') or {}).get('valid'):
            local_work.export_version(root,current,project.dir)
            if target=='delivery':
                folder=local_work.safe(root,'交付/'+current['build'][:12])
        elif target=='delivery':raise ValueError('这次还没有通过核对的模型。')
    demand(folder.is_dir(),'这个位置没有本轮记录，原文件保留在之前的工作区。')
    os.startfile(str(folder))
    return dict(opened=True)

def new(group):
    if group == HOME:
        return wf.new()
    board = read_index()
    demand(group in board['groups'], '工作区已变更，请重新选择。')
    obj = wf.new()
    board['threads'][obj.s['id']] = dict(group=group)
    wf.write(wf.ROOT/'workspaces.json', board)
    return obj

