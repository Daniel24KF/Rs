import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from report_unity_failure import report


class UnityDiagnosticsTests(unittest.TestCase):
    def test_bounded_errors_and_tail_redacted(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp, 'unity.log')
            log.write_text('error CS0001: fixture secret-value\n' * 500 + 'fixture tail\n')
            with patch.dict(os.environ, {'UNITY_PASSWORD': 'secret-value'}):
                text = report(log)
            self.assertIn('error CS0001', text)
            self.assertIn('fixture tail', text)
            self.assertNotIn('secret-value', text)
            self.assertLessEqual(len(text), 16000)

    def test_startup_noise_does_not_hide_distinct_compiler_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp, 'unity.log')
            log.write_text('Audio failed: benign\n' * 50 + 'Assets/A.cs(1,2): error CS0234: missing dependency\n' * 100 + 'Assets/B.cs(2,3): error CS0012: second dependency\n' + 'ordinary import\n' * 500)
            text = report(log)
            self.assertIn('error CS0234', text)
            self.assertIn('error CS0012', text)
            self.assertNotIn('Audio failed', text)

    def test_source_context_stays_inside_assets_and_is_bounded(self):
        from report_unity_failure import source_context
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp, 'project')
            (project / 'Assets').mkdir(parents=True)
            (project / 'Assets/A.cs').write_text('\n'.join('fixture line ' + str(i) for i in range(100)))
            log = Path(tmp, 'unity.log')
            log.write_text('Assets/A.cs(50,2): error CS0208: fixture\n' * 4 + 'Assets/../../outside.cs(1,2): error CS0208: fixture\n')
            contexts = source_context(log, project)
            self.assertEqual(len(contexts), 1)
            self.assertIn('50: fixture line 49', contexts[0])
            self.assertNotIn('fixture line 0', contexts[0])
            self.assertLessEqual(len(contexts[0]), 7000)

    def test_missing_log(self):
        self.assertIn('did not create', report('/nonexistent/unity.log'))

    def test_shell_preserves_actual_unity_exit_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            editor = Path(tmp, 'fake-editor')
            editor.write_text('#!/bin/sh\nexit 37\n')
            editor.chmod(0o755)
            for tool in ('SDK/platform-tools/adb', 'NDK/ndk-build', 'OpenJDK/bin/java'):
                path = Path(tmp) / 'Data/PlaybackEngines/AndroidPlayer' / tool
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text('#!/bin/sh\nexit 0\n')
                path.chmod(0o755)
            result = subprocess.run(['bash', 'scripts/build_android.sh', str(Path(tmp, 'unity.log'))], cwd=ROOT, env={**os.environ, 'UNITY_EDITOR_PATH': str(editor), 'HOME': tmp}, capture_output=True, text=True)
            self.assertEqual(result.returncode, 37, result.stderr)
            self.assertIn('::error::Unity build failure diagnostics:', result.stdout)
