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

    def test_missing_log(self):
        self.assertIn('did not create', report('/nonexistent/unity.log'))

    def test_shell_preserves_actual_unity_exit_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            editor = Path(tmp, 'fake-editor')
            editor.write_text('#!/bin/sh\nexit 37\n')
            editor.chmod(0o755)
            result = subprocess.run(['bash', 'scripts/build_android.sh', str(Path(tmp, 'unity.log'))], cwd=ROOT, env={**os.environ, 'UNITY_EDITOR_PATH': str(editor)}, capture_output=True, text=True)
            self.assertEqual(result.returncode, 37, result.stderr)
            self.assertIn('::error::Unity build failure diagnostics:', result.stdout)
