import importlib.util
from pathlib import Path
import os
import stat
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from patch_project import code_mask, patch, rewrite_calls, rewrite_mod_calls
from fix_compiler_errors import fix
from validate_archive import validate


class WorkflowGuardTests(unittest.TestCase):
    def test_workflows_require_exact_private_repository(self):
        expected = "if: github.event.repository.private == true && github.repository == 'Daniel24KF/dummywar-android'"
        for name in ('build-apk.yml', 'request-activation.yml'):
            with self.subTest(workflow=name):
                text = (ROOT / '.github/workflows' / name).read_text()
                job_guards = [line.strip() for line in text.splitlines()
                              if line.startswith('    if:')]
                self.assertEqual(job_guards, [expected])
                self.assertNotIn('rf-mobile-private', text)

    def test_build_and_retry_use_server_and_username_secrets(self):
        text = (ROOT / '.github/workflows/build-apk.yml').read_text()
        self.assertNotIn('UNITY_LICENSE', text)
        self.assertNotIn('secrets.UNITY_EMAIL', text)
        self.assertEqual(text.count('uses: game-ci/unity-builder@v4'), 2)
        for step in text.split('uses: game-ci/unity-builder@v4')[1:]:
            builder = step.split('\n      - ', 1)[0]
            self.assertIn('UNITY_EMAIL: ${{ secrets.UNITY_USERNAME }}', builder)
            self.assertIn('UNITY_PASSWORD: ${{ secrets.UNITY_PASSWORD }}', builder)
            self.assertIn('unityLicensingServer: ${{ secrets.UNITY_LICENSING_SERVER }}', builder)
        self.assertIn('UNITY_LICENSING_SERVER: ${{ secrets.UNITY_LICENSING_SERVER }}', text)
        self.assertLess(text.index('bash scripts/check_unity_license.sh'),
                        text.index('- name: Download and validate owned archive'))


class LicensePreflightTests(unittest.TestCase):
    def test_configuration_requires_server_and_credentials_without_logging_secrets(self):
        configured = {'UNITY_EMAIL': 'synthetic-user@example.invalid',
                      'UNITY_PASSWORD': 'synthetic-password-do-not-log',
                      'UNITY_LICENSING_SERVER': 'http://synthetic-license.invalid'}
        cases = [None, 'UNITY_EMAIL', 'UNITY_PASSWORD', 'UNITY_LICENSING_SERVER', 'all']
        for missing in cases:
            with self.subTest(missing=missing):
                env = {'PATH': os.environ.get('PATH', '/usr/bin:/bin'), **configured}
                for key in (configured if missing == 'all' else [missing]):
                    env.pop(key, None)
                result = subprocess.run(['bash', str(ROOT / 'scripts/check_unity_license.sh')],
                                        env=env, text=True, capture_output=True)
                self.assertEqual(result.returncode, 0 if missing is None else 1)
                for value in configured.values():
                    self.assertNotIn(value, result.stdout + result.stderr)
                if missing == 'UNITY_LICENSING_SERVER':
                    self.assertIn('Username/password alone', result.stdout)


class PatcherTests(unittest.TestCase):
    def test_masks_strings_comments_and_chars(self):
        source = '// SteelInput.GetAxis(x)\n"AssetBundle.LoadFromFile(x)"; @"SteelInput.GetButton(x)";\nSteelInput.GetAxis(x);'
        result, count = rewrite_calls(source)
        self.assertEqual(count, 1)
        self.assertTrue(result.startswith(source[:source.rfind('SteelInput')]))
        self.assertIn('global::RFMobile.MobileInput.GetAxis(x)', result)
        self.assertEqual(len(code_mask(source)), len(source))

    def test_all_input_and_bundle_variants(self):
        source = ';'.join('SteelInput.' + name + '(key)' for name in ('GetAxis', 'GetButton', 'GetButtonDown', 'GetButtonUp'))
        source += ';global::UnityEngine.AssetBundle.LoadFromMemoryAsync(data);AssetBundle.LoadFromFile(path)'
        result, count = rewrite_calls(source)
        self.assertEqual(count, 6)
        self.assertNotIn('global::global::', result)
        self.assertEqual(rewrite_calls(result), (result, 0))

    def test_other_namespaces_are_not_corrupted(self):
        source = 'Other.SteelInput.GetAxis(x); Other.AssetBundle.LoadFromFile(x);'
        self.assertEqual(rewrite_calls(source), (source, 0))

    def test_mod_filter_preserves_non_mod_io(self):
        source = 'Directory.GetFiles(Path.Combine(a,b), "*.rfc", SearchOption.AllDirectories); Directory.GetFiles(path,"*.png"); System.IO.Directory.EnumerateFiles(path,"*.rfl");'
        result, count = rewrite_mod_calls(source)
        self.assertEqual(count, 2)
        self.assertIn('Directory.GetFiles(path,"*.png")', result)
        self.assertEqual(rewrite_mod_calls(result), (result, 0))

    def test_variable_mod_filters_require_review(self):
        source = 'Directory.GetFiles(path, filter);'
        self.assertEqual(rewrite_mod_calls(source), (source, 0))

    def test_project_is_repeatable_and_preserves_guids(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            assets = root / 'Assets'
            assets.mkdir()
            (root / 'ProjectSettings').mkdir()
            (root / 'ProjectSettings/ProjectVersion.txt').write_text('m_EditorVersion: 2021.3.1f1\n')
            (assets / 'Steam.cs').write_text('namespace Steamworks { public class Example {} }')
            (assets / 'SteamManager.cs').write_text('public class SteamManager {}')
            (assets / 'SteelInput.cs').write_text('public class SteelInput { float X() { return SteelInput.GetAxis(x); } }')
            (assets / 'ModManager.cs').write_text('public class ModManager { void Scan() { Directory.GetFiles(path,"*.rfc"); } }')
            (assets / 'Player.cs').write_text('class Player { float X() { return SteelInput.GetAxis(x); } }')
            (assets / 'Player.cs.meta').write_text('fileFormatVersion: 2\nguid: originalguid\n')
            (assets / 'steam_api64.dll.meta').write_text('PluginImporter:\n  enabled: 1\n')
            report = patch(root, root / 'report.json')
            self.assertEqual(report['rewritten_calls'], 1)
            self.assertEqual(report['mod_enumerations_redirected'], 1)
            self.assertIn('Source engine differs', '\n'.join(report['warnings']))
            snapshot = {str(p.relative_to(root)): p.read_bytes() for p in root.rglob('*') if p.is_file() and p.name != 'report.json'}
            patch(root, root / 'report.json')
            after = {str(p.relative_to(root)): p.read_bytes() for p in root.rglob('*') if p.is_file() and p.name != 'report.json'}
            self.assertEqual(snapshot, after)
            self.assertIn('originalguid', (assets / 'Player.cs.meta').read_text())
            self.assertIn('SteelInput.GetAxis', (assets / 'SteelInput.cs').read_text())
            self.assertIn('enabled: 0', (assets / 'steam_api64.dll.meta').read_text())
            for name in ('DeviceTierManager.cs', 'MobileTouchHUD.cs', 'SteamworksShim.cs'):
                self.assertTrue((assets / 'Scripts/Mobile' / name).is_file())
            self.assertTrue((assets / 'Editor/RFMobile/MobileBuild.cs').is_file())

    def test_invalid_project_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                patch(Path(tmp), Path(tmp) / 'report.json')


class CompilerFixTests(unittest.TestCase):
    def test_known_static_ambiguity_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'Assets').mkdir()
            logs = root / 'logs'
            logs.mkdir()
            source = root / 'Assets/Player.cs'
            source.write_text('Object.Destroy(x); // Object.Destroy(x);\nMissing.GameLogic();\n')
            (logs / 'unity.log').write_text("Assets/Player.cs(1,1): error CS0104: 'Object' is an ambiguous reference between 'UnityEngine.Object' and 'System.Object'\nAssets/Player.cs(2,1): error CS0103: Missing\n")
            report = fix(root, logs)
            self.assertEqual(report['changed'], ['Assets/Player.cs:1'])
            self.assertEqual(len(report['compiler_errors']), 2)
            self.assertEqual(source.read_text(), 'UnityEngine.Object.Destroy(x); // Object.Destroy(x);\nMissing.GameLogic();\n')

    def test_unknown_error_does_not_change_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'Assets').mkdir()
            (root / 'Assets/X.cs').write_text('Missing.Thing();')
            (root / 'unity.log').write_text('Assets/X.cs(1,1): error CS0103: Missing\n')
            self.assertEqual(fix(root, root)['changed'], [])
            self.assertEqual((root / 'Assets/X.cs').read_text(), 'Missing.Thing();')


class ArchiveTests(unittest.TestCase):
    def check_zip(self, name, should_pass):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'test.zip'
            with zipfile.ZipFile(path, 'w') as archive:
                archive.writestr(name, b'owned fixture')
            if should_pass:
                validate(path)
            else:
                with self.assertRaises(ValueError):
                    validate(path)

    def test_normal(self): self.check_zip('Ravenfield/Data/test.txt', True)
    def test_traversal(self): self.check_zip('../escape.txt', False)
    def test_backslash_traversal(self): self.check_zip('..\\escape.txt', False)
    def test_absolute(self): self.check_zip('/escape.txt', False)
    def test_windows_drive(self): self.check_zip('C:\\escape.txt', False)
    def test_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'test.zip'
            info = zipfile.ZipInfo('link')
            info.create_system = 3
            info.external_attr = (stat.S_IFLNK | 0o777) << 16
            with zipfile.ZipFile(path, 'w') as archive:
                archive.writestr(info, '../outside')
            with self.assertRaises(ValueError): validate(path)


if __name__ == '__main__':
    unittest.main()
