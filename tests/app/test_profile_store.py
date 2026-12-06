"""配置档案存储与迁移的单测。"""

import json
import tempfile
import unittest
from pathlib import Path

from kotonebot.app.profile import (
    ConfigModel,
    MigrationChain,
    MigrationContext,
    MigrationMessage,
    MigrationStep,
    Profile,
    ProfileLoadError,
    ProfilePaths,
    ProfileStore,
    SharedSettings,
    get_deferred_messages,
)


class _TaskConfig(ConfigModel):
    """测试用的任务配置。"""

    enabled: bool = False


class _TestProfile(Profile):
    """测试用的档案模型。"""

    version: int = 1
    name: str = 'default'
    tasks: _TaskConfig = _TaskConfig()


class _TestShared(SharedSettings):
    """测试用的共享偏好模型。"""

    version: int = 1


class _BumpStep(MigrationStep):
    """把档案 version 从 1 升到 2 的测试迁移步骤。"""

    def __init__(self) -> None:
        self.calls = 0

    def check_needed(self, ctx: MigrationContext) -> bool:
        return any(ctx.read(p).get('version', 0) < 2 for p in ctx.profiles)

    def apply(self, ctx: MigrationContext) -> None:
        self.calls += 1
        for path in ctx.profiles:
            data = ctx.read(path)
            if data.get('version', 0) < 2:
                data['version'] = 2
                ctx.write(path, data)
        ctx.messages.append(MigrationMessage(text='已升级到 v2', old_version='v1', new_version='v2'))


class ProfileStoreTests(unittest.TestCase):
    """档案 CRUD、共享偏好与布局的单测。"""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / 'conf'
        self.paths = ProfilePaths.of(self.root)
        self.store = ProfileStore(
            paths=self.paths,
            profile_model=_TestProfile,
            shared_model=_TestShared,
        )
        get_deferred_messages()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_create_writes_default_profile(self) -> None:
        profile = self.store.create('alpha')

        self.assertEqual(profile.name, 'alpha')
        self.assertEqual(profile.version, 1)
        self.assertTrue((self.root / 'profiles' / 'alpha.json').exists())
        self.assertEqual(self.store.list(), ['alpha'])

    def test_create_existing_raises_or_returns(self) -> None:
        self.store.create('alpha')
        with self.assertRaises(FileExistsError):
            self.store.create('alpha')
        self.assertEqual(self.store.create('alpha', exist='ok').name, 'alpha')

    def test_read_missing(self) -> None:
        with self.assertRaises(FileNotFoundError):
            self.store.read('missing')
        self.assertIsNone(self.store.read('missing', not_exist=None))
        created = self.store.read('missing', not_exist='create')
        self.assertEqual(created.name, 'missing')

    def test_write_then_read_roundtrip(self) -> None:
        profile = self.store.create('alpha')
        profile.tasks.enabled = True
        self.store.write('alpha', profile)

        loaded = self.store.read('alpha')
        self.assertTrue(loaded.tasks.enabled)

    def test_rename_updates_name_field(self) -> None:
        self.store.create('alpha')
        self.store.rename('alpha', 'beta')

        self.assertEqual(self.store.list(), ['beta'])
        self.assertEqual(self.store.read('beta').name, 'beta')

    def test_rename_conflicts(self) -> None:
        self.store.create('alpha')
        self.store.create('beta')
        with self.assertRaises(FileExistsError):
            self.store.rename('alpha', 'beta')
        with self.assertRaises(FileNotFoundError):
            self.store.rename('missing', 'gamma')

    def test_remove(self) -> None:
        self.store.create('alpha')
        self.store.remove('alpha')
        self.assertEqual(self.store.list(), [])
        with self.assertRaises(FileNotFoundError):
            self.store.remove('alpha')
        self.store.remove('alpha', not_exist='ok')

    def test_flat_layout(self) -> None:
        flat = ProfilePaths.of(self.root, profiles_dirname=None)
        store = ProfileStore(paths=flat, profile_model=_TestProfile, shared_model=_TestShared)

        store.create('alpha')

        self.assertTrue((self.root / 'alpha.json').exists())
        self.assertEqual(store.list(), ['alpha'])

    def test_underscore_files_are_not_profiles(self) -> None:
        self.store.create('alpha')
        (self.root / 'profiles' / '_scheduler.json').write_text('{}', encoding='utf-8')

        self.assertEqual(self.store.list(), ['alpha'])

    def test_write_leaves_no_temp_file(self) -> None:
        self.store.create('alpha')
        leftovers = list((self.root / 'profiles').glob('*.tmp'))
        self.assertEqual(leftovers, [])

    def test_shared_defaults_are_written(self) -> None:
        shared = self.store.read_shared()

        self.assertEqual(shared.version, 1)
        self.assertTrue((self.root / '_shared.json').exists())

    def test_shared_write_updates_cache(self) -> None:
        shared = self.store.read_shared()
        shared.interface.language = 'en_US'
        self.store.write_shared(shared)

        self.assertEqual(self.store.read_shared().interface.language, 'en_US')

    def test_invalid_json_raises_load_error(self) -> None:
        (self.root / 'profiles').mkdir(parents=True)
        (self.root / 'profiles' / 'broken.json').write_text('{', encoding='utf-8')

        with self.assertRaises(ProfileLoadError):
            self.store.read('broken')

    def test_invalid_fields_raise_load_error(self) -> None:
        (self.root / 'profiles').mkdir(parents=True)
        (self.root / 'profiles' / 'bad.json').write_text(
            json.dumps({'version': 'not-a-number', 'name': 'bad'}),
            encoding='utf-8',
        )

        with self.assertRaises(ProfileLoadError):
            self.store.read('bad')

    def test_document_roundtrip(self) -> None:
        document = _TestShared(version=1)
        document.hotkeys.start = 'F9'
        self.store.write_document('_extra.json', document)

        loaded = self.store.read_document('_extra.json', _TestShared)

        self.assertEqual(loaded.hotkeys.start, 'F9')
        self.assertTrue((self.root / '_extra.json').exists())

    def test_missing_document_raises(self) -> None:
        with self.assertRaises(FileNotFoundError):
            self.store.read_document('_missing.json', _TestShared)


class ProfileMigrationTests(unittest.TestCase):
    """迁移链的单测。"""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / 'conf'
        self.paths = ProfilePaths.of(self.root)
        get_deferred_messages()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _make_store(self, step: _BumpStep) -> ProfileStore[_TestProfile, _TestShared]:
        return ProfileStore(
            paths=self.paths,
            profile_model=_TestProfile,
            shared_model=_TestShared,
            migration_chain=MigrationChain(steps=[step]),
        )

    def test_migration_runs_once_and_reports(self) -> None:
        ProfileStore(paths=self.paths, profile_model=_TestProfile, shared_model=_TestShared).create('alpha')

        step = _BumpStep()
        store = self._make_store(step)
        self.assertEqual(store.read('alpha').version, 2)
        store.read('alpha')
        store.read_shared()

        self.assertEqual(step.calls, 1)
        messages = get_deferred_messages()
        self.assertEqual(len(messages), 1)
        self.assertEqual(messages[0].new_version, 'v2')

    def test_chain_is_idempotent(self) -> None:
        ProfileStore(paths=self.paths, profile_model=_TestProfile, shared_model=_TestShared).create('alpha')
        chain = MigrationChain(steps=[_BumpStep()])

        first = chain.run(self.paths)
        second = chain.run(self.paths)

        self.assertEqual(len(first), 1)
        self.assertEqual(second, [])


if __name__ == '__main__':
    unittest.main()
