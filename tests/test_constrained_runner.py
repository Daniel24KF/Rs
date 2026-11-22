import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from cleanup_export_inputs import SCRATCH_PATHS, cleanup


class ScratchCleanupTests(unittest.TestCase):
    def project(self, root):
        (root / 'unity_project/Assets').mkdir(parents=True)
        (root / 'unity_project/ProjectSettings').mkdir()
        (root / 'unity_project/Assets/keep.cs').write_text('original export')

    def test_all_known_archives_and_raw_folders_removed_project_and_logs_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.project(root)
            (root / 'logs').mkdir()
            (root / 'logs/assetripper.log').write_text('diagnostics')
            for relative in SCRATCH_PATHS:
                path = root / relative
                if path.suffix == '.zip':
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text('synthetic archive')
                else:
                    path.mkdir(parents=True, exist_ok=True)
                    (path / 'fixture').write_text('temporary input')
            self.assertEqual(set(cleanup(root)), set(SCRATCH_PATHS))
            self.assertTrue((root / 'unity_project/Assets/keep.cs').is_file())
            self.assertTrue((root / 'logs/assetripper.log').is_file())
            self.assertEqual(cleanup(root), [])

    def test_no_project_means_no_deletion(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'raw_build').mkdir()
            with self.assertRaises(ValueError):
                cleanup(root)
            self.assertTrue((root / 'raw_build').is_dir())

    def test_scratch_symlink_is_unlinked_without_deleting_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.project(root)
            (root / 'raw_build').symlink_to(root / 'unity_project', target_is_directory=True)
            cleanup(root)
            self.assertFalse((root / 'raw_build').is_symlink())
            self.assertTrue((root / 'unity_project/Assets/keep.cs').is_file())

    def test_project_inside_scratch_is_rejected_before_any_deletion(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'work/game/Assets').mkdir(parents=True)
            (root / 'work/game/ProjectSettings').mkdir()
            (root / 'unity_project').symlink_to(root / 'work/game', target_is_directory=True)
            with self.assertRaises(ValueError):
                cleanup(root)
            self.assertTrue((root / 'work/game/Assets').is_dir())

    def test_symlinked_work_parent_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.project(root)
            (root / 'outside/game').mkdir(parents=True)
            (root / 'work').symlink_to(root / 'outside', target_is_directory=True)
            with self.assertRaises(ValueError):
                cleanup(root)
            self.assertTrue((root / 'outside/game').is_dir())


class SwapSetupTests(unittest.TestCase):
    def run_setup(self, root, **overrides):
        bin_path = root / 'bin'
        bin_path.mkdir(exist_ok=True)
        # Every privileged command is a fake that only records arguments. These
        # tests cannot allocate a real swap file or invoke the host sudo command.
        scripts = {
            'sudo': '''import json, os, sys
from pathlib import Path
with Path(os.environ['COMMAND_LOG']).open('a') as log:
    log.write(json.dumps(sys.argv[1:]) + '\\n')
command = sys.argv[1]
if command not in ('install', 'fallocate', 'dd', 'mkswap', 'swapon', 'swapoff', 'rm', 'sysctl'):
    sys.exit(99)
if command == 'fallocate' and os.getenv('MOCK_FALLOCATE_FAIL') == '1':
    sys.exit(1)
if command == 'swapon' and os.getenv('MOCK_SWAPON_FAIL') == '1':
    sys.exit(1)
''',
            'df': '''import os
free = int(os.getenv('MOCK_FREE_GIB', '32')) * 1024**3
print('Filesystem 1B-blocks Used Available Use% Mounted on')
print(f'fixture 100000000000 0 {free} 1% /')
''',
            'mountpoint': 'import sys\nsys.exit(1)\n',
            'swapon': "print('NAME TYPE SIZE USED PRIO')\n",
            'free': "print('synthetic memory report')\n",
        }
        for name, body in scripts.items():
            file = bin_path / name
            file.write_text('#!' + sys.executable + '\n' + body)
            file.chmod(0o755)
        env = {'PATH': str(bin_path) + ':' + os.environ.get('PATH', '/usr/bin:/bin'),
               'GITHUB_ACTIONS': 'true', 'RUNNER_OS': 'Linux', 'RUNNER_TEMP': str(root),
               'GITHUB_OUTPUT': str(root / 'outputs'), 'COMMAND_LOG': str(root / 'commands'),
               **overrides}
        result = subprocess.run(['bash', str(ROOT / 'scripts/setup_swap.sh')],
                                env=env, text=True, capture_output=True)
        calls = [json.loads(line) for line in (root / 'commands').read_text().splitlines()] if (root / 'commands').exists() else []
        return result, calls

    def test_swap_setup_and_dd_fallback_use_16_gib_and_restrict_permissions(self):
        for fallback in ('0', '1'):
            with self.subTest(fallback=fallback), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                result, calls = self.run_setup(root, MOCK_FALLOCATE_FAIL=fallback)
                self.assertEqual(result.returncode, 0, result.stderr)
                path = str(root / 'rf-mobile-build.swap')
                self.assertIn(['install', '-m', '600', '/dev/null', path], calls)
                self.assertIn(['fallocate', '-l', str(16 * 1024**3), path], calls)
                self.assertIn(['mkswap', path], calls)
                self.assertIn(['swapon', path], calls)
                self.assertIn('swap_file=' + path, (root / 'outputs').read_text())
                self.assertEqual(any(call[0] == 'dd' for call in calls), fallback == '1')
                self.assertFalse((root / 'rf-mobile-build.swap').exists())  # mocks never allocate

    def test_four_gib_build_profile_and_invalid_sizes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            result, calls = self.run_setup(root, RF_SWAP_SIZE_GIB='4')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn(['fallocate', '-l', str(4 * 1024**3), str(root / 'rf-mobile-build.swap')], calls)
        with tempfile.TemporaryDirectory() as tmp:
            result, calls = self.run_setup(Path(tmp), RF_SWAP_SIZE_GIB='not-a-size')
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(calls, [])

    def test_rejects_non_actions_and_insufficient_storage_without_privileged_calls(self):
        for overrides in ({'GITHUB_ACTIONS': 'false'}, {'MOCK_FREE_GIB': '17'}):
            with self.subTest(overrides=overrides), tempfile.TemporaryDirectory() as tmp:
                result, calls = self.run_setup(Path(tmp), **overrides)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('::error::', result.stdout)
                self.assertEqual(calls, [])

    def test_failed_activation_cleans_only_its_owned_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            result, calls = self.run_setup(root, MOCK_SWAPON_FAIL='1')
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(['swapoff', str(root / 'rf-mobile-build.swap')], calls)
            self.assertIn(['rm', '-f', '--', str(root / 'rf-mobile-build.swap')], calls)

    def test_existing_swap_path_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'rf-mobile-build.swap').write_text('do not overwrite')
            result, calls = self.run_setup(root)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(calls, [])
            self.assertEqual((root / 'rf-mobile-build.swap').read_text(), 'do not overwrite')


class ConstrainedWorkflowTests(unittest.TestCase):
    def test_swap_gc_scope_and_cleanup_order(self):
        text = (ROOT / '.github/workflows/build-apk.yml').read_text()
        self.assertIn("default: '7'", text)
        self.assertLess(text.index('python3 scripts/check_runner_resources.py'), text.index('run: bash scripts/setup_swap.sh'))
        self.assertLess(text.index('run: bash scripts/setup_swap.sh'), text.index('uses: buildalon/unity-setup@v3'))
        export = text.split('- name: Export recovered Unity project', 1)[1].split('\n      - ', 1)[0]
        self.assertIn("DOTNET_GCHeapHardLimit: '0x180000000'", export)
        self.assertEqual(int('0x180000000', 16), 6 * 1024**3)
        self.assertEqual(text.count('DOTNET_GCHeapHardLimit:'), 1)
        self.assertLess(export.index('python3 scripts/export_project.py'), export.index('python3 scripts/cleanup_export_inputs.py'))
        script = (ROOT / 'scripts/setup_swap.sh').read_text()
        self.assertIn('swapon --show --bytes', script)
        self.assertIn('free -h', script)
        self.assertIn("if: always() && (steps.swap.outcome == 'success' || steps.build_swap.outcome == 'success')", text)


if __name__ == '__main__':
    unittest.main()


class DiskPhaseTests(unittest.TestCase):
    def test_export_and_cleanup_precede_unity_install_and_build_swap(self):
        text = (ROOT / '.github/workflows/build-apk.yml').read_text()
        self.assertLess(text.index('python3 scripts/cleanup_export_inputs.py'), text.index('- name: Reclaim export swap'))
        self.assertLess(text.index('- name: Reclaim export swap'), text.index('uses: buildalon/unity-setup@v3'))
        self.assertLess(text.index('run: python3 scripts/patch_project.py'), text.index('uses: buildalon/unity-setup@v3'))
        phase = text.split('- name: Reclaim export swap', 1)[1].split('- name: Install host Unity', 1)[0]
        self.assertIn("RF_SWAP_SIZE_GIB: '4'", phase)
        self.assertLess(phase.index('sudo swapoff'), phase.index('sudo rm -f'))
        self.assertIn('refusing to resize an active swap file', phase)
        self.assertIn('steps.build_swap.outputs.swap_file || steps.swap.outputs.swap_file', text)
