import importlib.util
import json
import re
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
from patch_recovered_sources import patch as patch_recovered_sources
from fix_compiler_errors import compiler_contexts, fix, public_diagnostics
from validate_archive import validate


class WorkflowGuardTests(unittest.TestCase):
    def test_workflows_require_exact_repository(self):
        expected = "if: github.repository == 'Daniel24KF/Rs'"
        for name in ('build-apk.yml', 'request-activation.yml'):
            with self.subTest(workflow=name):
                text = (ROOT / '.github/workflows' / name).read_text()
                job_guards = [line.strip() for line in text.splitlines()
                              if line.startswith('    if:')]
                self.assertEqual(job_guards, [expected])
                self.assertNotIn('rf-mobile-private', text)

    def test_host_build_and_retry_use_editor_output(self):
        text = (ROOT / '.github/workflows/build-apk.yml').read_text()
        self.assertNotIn('game-ci/unity-builder', text)
        self.assertEqual(set(re.findall(r'secrets\.([A-Z_]+)', text)),
                         {'UNITY_EMAIL', 'UNITY_USERNAME', 'UNITY_PASSWORD', 'UNITY_LICENSE', 'RAVENFIELD_ARCHIVE_URL'})
        self.assertEqual(text.count('run: bash scripts/build_android.sh'), 2)
        self.assertEqual(text.count('UNITY_EDITOR_PATH: ${{ steps.unity_setup.outputs.unity-editor-path }}'), 3)
        self.assertIn('run: bash scripts/build_android.sh logs/unity-first.log', text)
        self.assertIn('run: bash scripts/build_android.sh logs/unity-retry.log', text)
        self.assertLess(text.index('bash scripts/check_unity_license.sh'),
                        text.index('- name: Download and validate owned archive'))

    def test_disk_cleanup_is_first_and_keeps_android_and_tools(self):
        text = (ROOT / '.github/workflows/build-apk.yml').read_text()
        steps = text.split('    steps:\n', 1)[1]
        first = steps.split('\n      - ', 1)[0]
        self.assertIn('uses: jlumbroso/free-disk-space@main', first)
        for setting in ('android: false', 'tool-cache: false', 'swap-storage: true'):
            self.assertIn(setting, first)

    def test_setup_and_personal_activation_with_post_return(self):
        text = (ROOT / '.github/workflows/build-apk.yml').read_text()
        self.assertIn('uses: buildalon/unity-setup@v3', text)
        for setting in ("unity-version: '2020.3.49f1'", 'build-targets: Android',
                        "allow-security-alert: 'true'", 'android-sdk-ndk-tools android-open-jdk'):
            self.assertIn(setting, text)
        self.assertIn('uses: buildalon/activate-unity-license@v3', text)
        for setting in ('license: personal', 'username: ${{ secrets.UNITY_EMAIL || secrets.UNITY_USERNAME }}',
                        'password: ${{ secrets.UNITY_PASSWORD }}', 'return-license: always'):
            self.assertIn(setting, text)
        self.assertLess(text.index('uses: buildalon/unity-setup@v3'),
                        text.index('uses: buildalon/activate-unity-license@v3'))
        self.assertLess(text.index('uses: buildalon/activate-unity-license@v3'),
                        text.index('- name: Export recovered Unity project'))
        for library in ('libgl1', 'libglu1-mesa', 'libgtk-3-0', 'libasound2', 'libnss3', 'libgbm1'):
            self.assertIn(library, text)


class LicensePreflightTests(unittest.TestCase):
    def test_username_password_or_license_file_satisfies_preflight(self):
        license_file = subprocess.run(['bash', str(ROOT / 'scripts/check_unity_license.sh')],
                                      env={'PATH': os.environ.get('PATH', '/usr/bin:/bin'),
                                           'UNITY_LICENSE': '<synthetic-license-data>'},
                                      text=True, capture_output=True)
        self.assertEqual(license_file.returncode, 0)
        self.assertNotIn('<synthetic-license-data>', license_file.stdout + license_file.stderr)

    def test_only_username_and_password_required_without_logging_secrets(self):
        configured = {'UNITY_USERNAME': 'synthetic-user@example.invalid',
                      'UNITY_PASSWORD': 'synthetic-password-do-not-log'}
        for missing in (None, 'UNITY_USERNAME', 'UNITY_PASSWORD', 'all'):
            with self.subTest(missing=missing):
                env = {'PATH': os.environ.get('PATH', '/usr/bin:/bin'), **configured}
                for key in (configured if missing == 'all' else [missing]):
                    env.pop(key, None)
                result = subprocess.run(['bash', str(ROOT / 'scripts/check_unity_license.sh')],
                                        env=env, text=True, capture_output=True)
                self.assertEqual(result.returncode, 0 if missing is None else 1)
                for value in configured.values():
                    self.assertNotIn(value, result.stdout + result.stderr)


class HostBuildTests(unittest.TestCase):
    def test_quoted_cli_arguments_logs_and_exit_status(self):
        with tempfile.TemporaryDirectory(prefix='unity host test ') as tmp:
            root = Path(tmp)
            editor = root / 'Fake Unity'
            capture = root / 'arguments.json'
            editor.write_text('#!/usr/bin/env python3\nimport json, os, sys\n'
                              'from pathlib import Path\n'
                              'Path(os.environ["CAPTURE_FILE"]).write_text(json.dumps(sys.argv[1:]))\n'
                              'sys.exit(int(os.environ["MOCK_EXIT"]))\n')
            editor.chmod(0o755)
            for status, log in ((0, 'logs/unity-first.log'), (23, 'logs/retry trace.log')):
                with self.subTest(status=status):
                    env = {'PATH': os.environ.get('PATH', '/usr/bin:/bin'),
                           'UNITY_EDITOR_PATH': str(editor), 'CAPTURE_FILE': str(capture),
                           'MOCK_EXIT': str(status)}
                    result = subprocess.run(['bash', str(ROOT / 'scripts/build_android.sh'), log],
                                            cwd=root, env=env, text=True, capture_output=True)
                    self.assertEqual(result.returncode, status, result.stderr)
                    self.assertEqual(json.loads(capture.read_text()), [
                        '-batchmode', '-quit', '-nographics',
                        '-projectPath', str(root / 'unity_project'),
                        '-buildTarget', 'Android', '-executeMethod',
                        'RFMobile.Editor.MobileBuild.Build', '-logFile', str(root / log)])
                    self.assertTrue((root / 'logs').is_dir())

    def test_missing_or_invalid_editor_is_rejected(self):
        for path in (None, '/not/an/installed/editor'):
            with self.subTest(path=path):
                env = {'PATH': os.environ.get('PATH', '/usr/bin:/bin')}
                if path is not None:
                    env['UNITY_EDITOR_PATH'] = path
                result = subprocess.run(['bash', str(ROOT / 'scripts/build_android.sh')],
                                        env=env, text=True, capture_output=True)
                self.assertNotEqual(result.returncode, 0)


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


class RecoveredSourcePatchTests(unittest.TestCase):
    def test_rewrites_only_decompiler_shaped_icavas_element_getter(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / 'Assets/TextMesh Pro/TMP_InputField.cs'
            source.parent.mkdir(parents=True)
            source.write_text('class TMP_InputField {\n'
                              '  UnityEngine.Transform UnityEngine.UI.ICanvasElement.get_transform() { return transform; }\n'
                              '  UnityEngine.Transform Other.get_transform() { return transform; }\n'
                              '}\n')
            self.assertEqual(patch_recovered_sources(tmp), ['TMP_InputField.cs'])
            result = source.read_text()
            self.assertIn('UnityEngine.UI.ICanvasElement.transform { get { return transform; } }', result)
            self.assertIn('Other.get_transform()', result)
            self.assertEqual(patch_recovered_sources(tmp), [])

    def test_adds_unsafe_namespace_for_official_dependency_calls(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / 'Assets/SharedStatic.cs'
            source.parent.mkdir(parents=True)
            dll = source.parent / 'System.Runtime.CompilerServices.Unsafe.dll'
            dll.write_bytes(b'official assembly placeholder')
            source.write_text('using System;\nnamespace Unity.Burst { class SharedStatic { void M() { Unsafe.As<int>(x); } } }')
            self.assertIn('SharedStatic.cs', patch_recovered_sources(tmp))
            self.assertIn('using System.Runtime.CompilerServices;\nnamespace Unity.Burst', source.read_text())

    def test_rewrites_only_named_zip_events_to_delegate_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / 'Assets/ZipFile.cs'
            source.parent.mkdir(parents=True)
            source.write_text('class ZipFile { public event System.EventHandler SaveProgress; public event System.EventHandler ZipError { add { _ZipError += value; } remove { _ZipError -= value; } } public event System.EventHandler ReadProgress; public event System.EventHandler ExtractProgress; public event System.EventHandler AddProgress; public event System.EventHandler Other; }\\n')
            self.assertEqual(patch_recovered_sources(tmp), ['ZipFile.cs'])
            result = source.read_text()
            self.assertRegex(result, r'public\s+System\.EventHandler SaveProgress;')
            self.assertRegex(result, r'public\s+System\.EventHandler ZipError;')
            self.assertRegex(result, r'public\s+System\.EventHandler ReadProgress;')
            self.assertRegex(result, r'public\s+System\.EventHandler ExtractProgress;')
            self.assertRegex(result, r'public\s+System\.EventHandler AddProgress;')
            self.assertIn('public event System.EventHandler Other;', result)
            self.assertEqual(patch_recovered_sources(tmp), [])

    def test_disables_conflicting_unsafe_source_only_when_official_dll_is_present(self):
        with tempfile.TemporaryDirectory() as tmp:
            assets = Path(tmp) / 'Assets'
            unsafe = assets / 'Plugins/Unsafe.cs'
            unsafe.parent.mkdir(parents=True)
            original = 'namespace System.Runtime.CompilerServices { public static class Unsafe {} }'
            unsafe.write_text(original)
            self.assertEqual(patch_recovered_sources(tmp), [])
            dll = assets / 'Plugins/RFMobileDependencies/System.Runtime.CompilerServices.Unsafe.dll'
            dll.parent.mkdir(parents=True)
            dll.write_bytes(b'official assembly placeholder')
            self.assertEqual(patch_recovered_sources(tmp), ['Unsafe.cs'])
            content = unsafe.read_text()
            self.assertIn('#if false', content)
            self.assertIn(original, content)
            self.assertEqual(patch_recovered_sources(tmp), [])


class CompilerFixTests(unittest.TestCase):
    def test_conversion_context_redacts_identifiers(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / 'Assets/TileHandler.cs'
            source.parent.mkdir(parents=True)
            source.write_text('class TileHandler { void M() { target = (Int3) position; } }\\n')
            errors = ["Assets/TileHandler.cs(1,53): error CS0030: Cannot convert type 'UnityEngine.Vector2' to 'Pathfinding.Int3'"]
            contexts = compiler_contexts(tmp, errors)
            self.assertEqual(len(contexts), 1)
            self.assertIn('conversion expression shape=', contexts[0])
            self.assertNotIn('target', contexts[0])
            self.assertNotIn('position', contexts[0])

    def test_event_context_reports_operation_type_without_source_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / 'Assets/ZipFile.cs'
            source.parent.mkdir(parents=True)
            source.write_text('class ZipFile { void Raise() { SaveProgress(this, args); } }\\n')
            errors = ["Assets/ZipFile.cs(1,39): error CS0079: The event 'ZipFile.SaveProgress' can only appear on the left hand side of += or -="]
            contexts = compiler_contexts(tmp, errors)
            self.assertEqual(contexts, ['ZipFile.cs:1: event SaveProgress expression=invoke'])
            self.assertNotIn('Raise()', '\\n'.join(contexts))

    def test_public_diagnostics_include_only_source_basename_and_line(self):
        lines = ["Assets/private/Game.cs(9,4): error CS0246: The type or namespace name 'Thing' could not be found [Assets/private/Game.csproj]"]
        self.assertEqual(public_diagnostics(lines), ["Game.cs:9: CS0246: The type or namespace name 'Thing' could not be found"])
        self.assertNotIn('Assets/private', public_diagnostics(lines)[0])

    def test_vector2_to_int3_fixes_only_reported_bare_identifier_casts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'Assets').mkdir()
            logs = root / 'logs'
            logs.mkdir()
            source = root / 'Assets/TileHandler.cs'
            original = 'class TileHandler { void M() { target = new Pathfinding.Int3(((Pathfinding.Int3) vector).x, ((Pathfinding.Int3) vector).y); } }\n'
            source.write_text(original)
            (logs / 'unity.log').write_text("Assets/TileHandler.cs(1,63): error CS0030: Cannot convert type 'UnityEngine.Vector2' to 'Pathfinding.Int3'\nAssets/TileHandler.cs(1,94): error CS0030: Cannot convert type 'UnityEngine.Vector2' to 'Pathfinding.Int3'\n")
            result = fix(root, logs)
            self.assertEqual(result['changed'], ['Assets/TileHandler.cs:1'])
            self.assertEqual(source.read_text().count('new Pathfinding.Int3((UnityEngine.Vector3)vector)'), 2)
            self.assertEqual(len(result['compiler_errors']), 2)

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
