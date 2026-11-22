from pathlib import Path
import importlib.util
import os
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('android_prefs', ROOT / 'scripts/configure_unity_android.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class UnityBuildRuntimeTests(unittest.TestCase):
    def tools(self, root):
        editor = root / 'Editor/Unity'
        editor.parent.mkdir(parents=True)
        android = editor.parent / 'Data/PlaybackEngines/AndroidPlayer'
        for name in ('SDK/platform-tools/adb', 'NDK/ndk-build', 'OpenJDK/bin/java'):
            tool = android / name
            tool.parent.mkdir(parents=True, exist_ok=True)
            tool.write_text('#!/bin/sh\nexit 0\n')
            tool.chmod(0o755)
        return editor

    def test_prefs_preserve_unrelated_settings_and_are_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            editor = self.tools(root)
            prefs = root / '.config/unity3d/prefs'
            prefs.parent.mkdir(parents=True)
            prefs.write_text('<unity_prefs><pref name="unrelated" type="int">42</pref>'
                             '<pref name="JdkPath" type="string">old</pref></unity_prefs>')
            module.configure(editor, root)
            first = prefs.read_bytes()
            module.configure(editor, root)
            self.assertEqual(first, prefs.read_bytes())
            values = {p.get('name'): p.text for p in ET.parse(prefs).getroot()}
            self.assertEqual(values['unrelated'], '42')
            self.assertTrue(values['JdkPath'].endswith('/AndroidPlayer/OpenJDK'))
            self.assertEqual(values['AndroidNdkRoot'], values['AndroidNdkRootR19'])
            self.assertEqual(prefs.stat().st_mode & 0o777, 0o600)

    def test_missing_tools_fail_before_writing_prefs(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(RuntimeError):
                module.configure(Path(tmp) / 'Unity', tmp)
            self.assertFalse((Path(tmp) / '.config/unity3d/prefs').exists())

    def test_launcher_streams_logs_and_preserves_failure_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            editor = self.tools(root)
            editor.write_text('#!/bin/bash\nwhile (($#)); do\n'
                              'if [[ "$1" == -logFile ]]; then shift; log="$1"; fi\nshift\ndone\n'
                              'echo "fake Unity progress" >> "$log"\necho "launcher progress"\nexit 7\n')
            editor.chmod(0o755)
            env = dict(os.environ, HOME=tmp, UNITY_EDITOR_PATH=str(editor))
            result = subprocess.run(['bash', 'scripts/build_android.sh', str(root / 'unity.log')],
                                    cwd=ROOT, env=env, capture_output=True, text=True, timeout=15)
            self.assertEqual(result.returncode, 7, result.stderr)
            self.assertIn('fake Unity progress', result.stdout)
            self.assertIn('launcher progress', result.stdout)
            env['RF_PRIVATE_DIAGNOSTICS'] = 'false'
            public = subprocess.run(['bash', 'scripts/build_android.sh', str(root / 'public.log')],
                                    cwd=ROOT, env=env, capture_output=True, text=True, timeout=15)
            self.assertEqual(public.returncode, 7, public.stderr)
            self.assertNotIn('fake Unity progress', public.stdout)
            self.assertNotIn('launcher progress', public.stdout)
            self.assertIn('suppressed in public Actions', public.stdout)

    def test_cold_build_and_job_time_limits(self):
        workflow = (ROOT / '.github/workflows/build-apk.yml').read_text()
        job = workflow.split('  build:', 1)[1].split('    steps:', 1)[0]
        self.assertIn('timeout-minutes: 180', job)
        for name, minutes in (('Compile ARM64 IL2CPP APK on the host', 120),
                              ('Retry once only after a recognized fix', 55)):
            step = workflow.split('- name: ' + name, 1)[1].split('\n      - ', 1)[0]
            self.assertIn(f'timeout-minutes: {minutes}', step)
