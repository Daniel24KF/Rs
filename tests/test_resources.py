from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from check_runner_resources import evaluate_resources, main


class ResourcePreflightTests(unittest.TestCase):
    def test_exact_resource_boundaries_pass(self):
        self.assertEqual(evaluate_resources(7, 7, 28), [])

    def test_ram_failure_reports_actual_and_required_without_lowering_threshold(self):
        errors = evaluate_resources(7, 6.75, 80)
        self.assertEqual(len(errors), 1)
        self.assertIn('actual=6.75 GiB', errors[0])
        self.assertIn('required=7.00 GiB', errors[0])
        self.assertIn('larger runner_label', errors[0])
        self.assertIn('has not been lowered', errors[0])

    def test_disk_failure_and_multiple_failures(self):
        errors = evaluate_resources(7, 8, 27)
        self.assertEqual(len(errors), 1)
        self.assertIn('Insufficient disk', errors[0])
        self.assertEqual(len(evaluate_resources(7, 6, 27)), 2)

    def test_invalid_or_nonfinite_thresholds_are_rejected(self):
        for minimum in (float('nan'), float('inf'), 0, -1, 129):
            with self.subTest(minimum=minimum), self.assertRaises(ValueError):
                evaluate_resources(minimum, 8, 80)

    def test_cli_emits_github_annotations_and_small_json_report(self):
        previous = Path.cwd()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                os.chdir(tmp)
                for ram, expected in ((6, 1), (8, 0)):
                    with self.subTest(ram=ram):
                        output = io.StringIO()
                        with patch('sys.argv', ['check_runner_resources.py', '--minimum-ram-gib', '7']), \
                             patch('check_runner_resources.os.sysconf', side_effect=[ram * 1024**3, 1]), \
                             patch('check_runner_resources.shutil.disk_usage', return_value=SimpleNamespace(free=80 * 1024**3)), \
                             redirect_stdout(output):
                            status = main()
                        self.assertEqual(status, expected)
                        self.assertIn(f'::notice::Runner resources: RAM={ram:.2f}', output.getvalue())
                        self.assertEqual('::error::Insufficient RAM' in output.getvalue(), bool(expected))
                        report = json.loads(Path('logs/runner-resources.json').read_text())
                        self.assertEqual(report['ram_gib'], ram)
                        self.assertEqual(report['minimum_ram_gib'], 7)
                        self.assertEqual(report['minimum_disk_gib'], 28)
        finally:
            os.chdir(previous)

    def test_workflow_exposes_preflight_failures_and_skips_false_build_failure(self):
        text = (ROOT / '.github/workflows/build-apk.yml').read_text()
        self.assertNotIn('::error::Cannot verify repository privacy', text)
        self.assertNotIn('::error::Repository is not private', text)
        self.assertIn("contains(fromJSON('[\"Daniel24KF/Rs\",\"rajaDevs/rs2\"]'), github.repository)", text)
        self.assertIn('::notice::Unity credential configuration is present', text)
        self.assertLess(text.index('python3 scripts/check_runner_resources.py'),
                        text.index('- name: Install extraction tools'))
        verification = text.split('- name: Verify build outcome and APK exists', 1)[1].split('\n      - ', 1)[0]
        self.assertIn("if: always() && !cancelled() && (steps.unity.outcome == 'success' || steps.unity.outcome == 'failure')", verification)


if __name__ == '__main__':
    unittest.main()
