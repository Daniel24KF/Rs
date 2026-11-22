from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import urllib.error

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from export_project import call, main, redact


class ExportDiagnosticsTests(unittest.TestCase):
    def test_failed_http_response_includes_local_route_and_bounded_body(self):
        error = urllib.error.HTTPError('http://127.0.0.1/LoadFolder', 500, 'error', {}, io.BytesIO(b'fixture export problem'))
        with patch('export_project.urllib.request.urlopen', side_effect=error), self.assertRaisesRegex(RuntimeError, '/LoadFolder returned HTTP 500: fixture export problem'):
            call('http://127.0.0.1', '/LoadFolder', {'Path': 'fixture'})

    def test_report_and_annotations_include_tail_without_secrets(self):
        previous = Path.cwd()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                os.chdir(tmp)
                Path('logs').mkdir()
                Path('logs/assetripper.log').write_text('discarded prefix' * 1000 + '\nfixture fatal error secret-fixture-value\n')
                output = io.StringIO()
                with patch.dict(os.environ, {'UNITY_PASSWORD': 'secret-fixture-value'}), \
                     patch('export_project.run', side_effect=RuntimeError('fixture failure secret-fixture-value')), \
                     redirect_stdout(output):
                    self.assertEqual(main(), 1)
                report = json.loads(Path('logs/export-failure.json').read_text())
                self.assertIn('fixture fatal error', report['diagnostic_tail'])
                self.assertLessEqual(len(report['diagnostic_tail']), 4096)
                self.assertNotIn('secret-fixture-value', output.getvalue() + json.dumps(report))
                self.assertIn('::error::AssetRipper export failed:', output.getvalue())
                self.assertIn('::error::AssetRipper diagnostic tail:', output.getvalue())
        finally:
            os.chdir(previous)

    def test_success_does_not_emit_failure_report(self):
        with patch('export_project.run', return_value=None), patch('export_project.Path.write_text') as write:
            self.assertEqual(main(), 0)
            write.assert_not_called()
