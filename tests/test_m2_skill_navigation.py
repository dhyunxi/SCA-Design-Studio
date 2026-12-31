"""M2 offline checks. SDK demand and Desk disk access are isolated in Desk tests.

The navigation boundary check uses a real Windows directory junction, or a
directory symlink on POSIX. The Desk safe() adapter remains restricted to
temporary directories. These checks do not establish LLM or CAD correctness.
"""
from copy import deepcopy
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / '需求工作台'
sys.path.insert(0, str(APP))
from design_kit import skill_navigation as nav


def demand(ok, message):
    if not ok:
        raise ValueError(message)


def isolated(name, file, dependencies):
    spec = importlib.util.spec_from_file_location(name, APP / file)
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, dependencies):
        spec.loader.exec_module(module)
    return module


class NavigationTests(unittest.TestCase):
    def setUp(self):
        self.lib = nav.Library()

    def test_task_routing(self):
        for ctx, expected in [({}, 'new_part'), ({'request': '做轴与轮装配'}, 'assembly'),
                ({'plan': {'kind': 'assembly'}}, 'assembly'),
                ({'pending': {'components': [{'id': 'wheel'}]}}, 'assembly'),
                ({'goal': 'modify', 'request': '改长20mm'}, 'parameters'),
                ({'task': 'edit_features', 'request': '增加槽'}, 'features'),
                ({'mode': 'diagnose'}, 'inspect'), ({'request': '导出STEP'}, 'export'),
                ({'task': 'repair_structure', 'request': '改长'}, 'repair'),
                ({'workshop': {'connections': None}}, 'new_part')]:
            with self.subTest(ctx=ctx):
                self.assertEqual(nav.recommend(ctx), expected)

    def test_navigation_and_listing_never_read_source(self):
        with patch.object(self.lib, '_read_source', side_effect=AssertionError('eager load')):
            self.assertEqual(nav.navigation({})['recommended'], 'new_part')
            self.assertIn('skills/tasks/repair.md', self.lib.paths())
            self.lib.load('skills/index.json')
            self.lib.load('skills/repair/index.json')
            for key in nav.TASKS:
                text, meta = self.lib.load('skills/tasks/' + key + '.md')
                self.assertIn('能力边界', text)
                self.assertEqual(meta['task_id'], key)
                for method in nav.TASKS[key][3]:
                    path = 'skills/methods/' + method + '.json'
                    self.assertIn(path, text)
                    self.lib.load(path)

    def test_all_registered_local_sources_match_pins(self):
        count = 0
        for path, source in self.lib.refs.items():
            if source.startswith('https:'):
                continue
            body, meta = self.lib.load(path)
            self.assertTrue(meta['version'])
            self.assertEqual(meta['content_sha256'], nav.digest(body.encode()))
            self.assertEqual(meta['source'], source)
            count += 1
        self.assertGreater(count, 20)

    def test_all_repair_topics_load_without_importing_sdk(self):
        with patch.object(nav, 'find_spec', return_value=None):
            for topic in nav.TOPICS:
                body, meta = self.lib.load('skills/repair/' + topic + '.json')
                self.assertEqual(json.loads(body)['heading'], nav.TOPICS[topic][1])
                self.assertEqual(meta['kind'], 'repair')
                self.assertNotIn('simplecadapi', sys.modules)

    def test_connection_cards_are_read_on_demand(self):
        for key, row in self.lib.cards.items():
            text, meta = self.lib.load('skills/connections/' + key + '.json')
            self.assertIsInstance(json.loads(text), dict)
            self.assertEqual(meta['version'], row['version'])

    def test_external_links_are_explicitly_unavailable(self):
        paths = [p for p, s in self.lib.refs.items() if s.startswith('https:')]
        self.assertTrue(paths)
        for path in paths:
            with self.assertRaisesRegex(ValueError, '不联网'):
                self.lib.load(path)

    def test_unregistered_paths_fail(self):
        for path in ['skills/../methods.json', '/etc/passwd', 'skills/tasks/unknown.md',
                     'skills/references/unknown.md', 'skills/connections/../../sources.json']:
            with self.subTest(path=path), self.assertRaises(ValueError):
                self.lib.load(path)

    def test_tampered_and_unpinned_sources_fail(self):
        self.lib.manifest = deepcopy(self.lib.manifest)
        key = 'sources/agentcad/holes/guide.md'
        self.lib.manifest['files'][key]['sha256'] = '0' * 64
        with self.assertRaisesRegex(ValueError, '摘要与固定版本不一致'):
            self.lib._read_source('agentcad:holes')
        del self.lib.manifest['files'][key]
        with self.assertRaisesRegex(ValueError, '没有固定摘要'):
            self.lib._read_source('agentcad:holes')

    def test_missing_source_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            self.lib.base = Path(directory)
            with self.assertRaisesRegex(ValueError, '本地未提供'):
                self.lib._read_source('agentcad:holes')

    def test_oversized_source_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            self.lib.base = Path(directory)
            path = self.lib.base / 'sources/agentcad/holes/guide.md'
            path.parent.mkdir(parents=True)
            path.write_bytes(b'x' * (512 * 1024 + 1))
            with self.assertRaisesRegex(ValueError, '超过512KB'):
                self.lib._read_source('agentcad:holes')

    def test_directory_link_outside_library_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            self.lib.base = root / 'library'
            link = self.lib.base / 'sources/agentcad/holes'
            link.parent.mkdir(parents=True)
            target = root / 'outside'
            target.mkdir()
            source = nav.BASE / 'sources/agentcad/holes/guide.md'
            expected = source.read_bytes()
            (target / 'guide.md').write_bytes(expected)
            if os.name == 'nt':
                subprocess.run(['cmd.exe', '/d', '/c', 'mklink', '/J', str(link), str(target)],
                               check=True, capture_output=True)
            else:
                link.symlink_to(target, target_is_directory=True)
            try:
                self.assertEqual(link.resolve(), target)
                self.assertFalse((link / 'guide.md').resolve().is_relative_to(self.lib.base))
                with self.assertRaisesRegex(ValueError, '不能离开'):
                    self.lib._read_source('agentcad:holes')
            finally:
                # Remove only the temporary link, never recurse through its target.
                if os.name == 'nt':
                    link.rmdir()
                else:
                    link.unlink()
            self.assertEqual((target / 'guide.md').read_bytes(), expected)

    def test_missing_repair_section_is_not_a_success(self):
        with patch.object(self.lib, '_read_source', return_value=('# Unrelated\n', {})):
            with self.assertRaisesRegex(ValueError, '缺少该主题正文'):
                self.lib.load('skills/repair/boolean.json')

    def test_context_recomputes_stale_navigation(self):
        module = isolated('m2_context', 'context_pack.py', {'assembly': types.ModuleType('assembly')})
        ctx = {'goal': 'modify', 'request': '加孔', 'skill_navigation': {'recommended': 'export'}}
        packet = module.prepare(ctx)
        self.assertEqual(packet['skill_navigation']['recommended'], 'features')
        self.assertEqual(ctx['skill_navigation']['recommended'], 'export')
        packet['design'] = {'components': []}
        module.repair(packet, {}, ctx, [])
        self.assertEqual(packet['skill_navigation']['recommended'], 'repair')


class DeskTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        geometry = types.ModuleType('geometry')
        geometry.demand = demand
        geometry.FUN = {}; geometry.MATH = set(); geometry.QL = set()
        dependency_patch = patch.dict(sys.modules, {'geometry': geometry})
        dependency_patch.start()
        self.addCleanup(dependency_patch.stop)
        self.work = isolated('m2_local_work', 'design_kit/local_work.py', {'geometry': geometry})

        def portable_safe(root, key, **kwargs):
            root = Path(root).resolve()
            demand(root.is_relative_to(self.root), 'test root only')
            path = root / key
            demand(not Path(key).is_absolute() and '..' not in Path(key).parts and
                   path.resolve().is_relative_to(root), 'test path escape')
            return path

        self.patch = patch.object(self.work, 'safe', portable_safe)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.desk = self.work.Desk(self.root, self.root / 'project', 'a' * 32)
        self.desk.select_skills({'task': 'segment', 'plan': {'kind': 'assembly'},
                               'current': {'name': '轮', 'bodies': ['wheel_body']}, 'targets': [{'id': 'wheel'}]})

    def execute(self, tool, *ids):
        return self.desk.execute({'tool': tool, 'ids': list(ids)}, {}, {}, lambda p: None)

    def test_startup_and_listing_do_not_materialize_bodies(self):
        with patch.object(self.desk.skill_library, 'load', side_effect=AssertionError('eager load')):
            output = self.execute('list_files', 'skills/')
            self.assertIn('skills/index.json', output['files'])
            self.desk.index()
        self.assertFalse((self.desk.directory / 'skills').exists())
        self.assertEqual(self.desk.skill_events, [])
        manual = json.loads(self.desk.read('rules/manual.json'))
        self.assertIn('path', manual['boolean'])
        self.assertNotIn('excerpt', manual['boolean'])

    def test_partial_read_materializes_only_one_card_and_records_range(self):
        result = self.execute('read_file', 'skills/methods/fit.json', '1', '3')
        self.assertNotIn('error', result)
        self.assertTrue(result['partial'])
        self.assertEqual(len(list((self.desk.directory / 'skills').rglob('*.json'))), 1)
        event = json.loads(self.desk.read('run/skills.json'))[0]
        self.assertEqual(event['group'], '轮')
        self.assertEqual(event['targets'], ['wheel'])
        self.assertEqual(event['status'], 'read')
        self.assertEqual(event['requested_range'], ['1', '3'])
        self.assertEqual(event['returned_chars'], len(result['stdout']))
        self.assertEqual(event['content_sha256'], result['skill']['content_sha256'])
        self.assertNotIn('verified', event)

    def test_reference_read_has_source_pin_and_does_not_load_siblings(self):
        lib = self.desk.skill_library
        path = next(p for p, s in lib.refs.items() if s == 'agentcad:holes')
        output = self.execute('read_file', './' + path, '1', '5')
        self.assertEqual(output['skill']['source'], 'agentcad:holes')
        self.assertEqual(output['skill']['sha256'], lib.manifest['files']['sources/agentcad/holes/guide.md']['sha256'])
        self.assertEqual(len(list((self.desk.directory / 'skills').rglob('*.md'))), 1)

    def test_failed_read_is_recorded_and_cannot_claim_source(self):
        path = next(p for p, s in self.desk.skill_library.refs.items() if s.startswith('https:'))
        output = self.execute('read_file', path)
        self.assertIn('error', output)
        event = self.desk.skill_events[-1]
        self.assertEqual(event['status'], 'failed')
        self.assertNotIn('sha256', event)
        self.assertFalse(event['ok'])

    def test_search_only_loaded_resources(self):
        self.execute('read_file', 'skills/methods/fit.json')
        before = set(self.desk.paths)
        with patch.object(self.desk.skill_library, '_read_source', side_effect=AssertionError('eager load')):
            self.execute('search_files', '配合', 'skills/')
        self.assertEqual(set(self.desk.paths), before)
        self.assertFalse((self.desk.directory / 'skills/references').exists())
        self.assertEqual(len(self.desk.skill_events), 1)

    def test_invalid_range_and_skill_write_are_rejected(self):
        output = self.execute('read_file', 'skills/methods/fit.json', '0', '400')
        self.assertIn('error', output)
        self.assertEqual(self.desk.skill_events[-1]['status'], 'failed')
        output = self.execute('write_file', 'skills/tasks/new_part.md', 'replace')
        self.assertIn('error', output)

    def test_read_bound_and_each_round_context_are_preserved(self):
        self.desk.select_skills({'task': 'repair_structure', 'targets': [{'id': 'shaft'}]})
        output = self.execute('read_file', 'skills/index.json', '1', '300')
        self.assertLessEqual(len(output['stdout']), self.work.READ_LIMIT)
        self.assertEqual(output['skill']['navigation']['recommended'], 'repair')
        self.assertEqual(output['skill']['targets'], ['shaft'])
        saved = json.loads(self.desk.read('inputs/skill_selection.json'))
        self.assertEqual(saved['navigation']['recommended'], 'repair')
        empty = self.execute('read_file', 'skills/tasks/repair.md', '50000', '10')
        self.assertEqual(empty['skill']['status'], 'empty')
        self.assertEqual(empty['skill']['task'], 'repair_structure')
        self.assertEqual(empty['skill']['task_id'], 'repair')


if __name__ == '__main__':
    unittest.main()
