import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from download_archive import ArchiveDownloadError, curl_fetch, download, drive_confirmation_url, main

URL = 'https://filebin.net/fixture/Ravenfield.zip'
WARNING = b'<!doctype html><html><h1>Heads up!</h1><a>Proceed to download</a></html>'


def zip_bytes(name='Ravenfield/Data/fixture.txt'):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, 'w') as archive:
        archive.writestr(name, b'synthetic owned fixture')
    return stream.getvalue()


def responses(*items):
    """Fake curl: (body, status, optional verified-cookie), never any networking."""
    pending = iter(items)

    def fetch(url, output, cookies):
        body, status, cookie = next(pending)
        output.write_bytes(body)
        if cookie:
            cookies.write_text('# Netscape HTTP Cookie File\n#HttpOnly_filebin.net\tFALSE\t/\tTRUE\t0\tverified\tprivate-cookie-value\n')
        return {'curl_exit': 0 if status < 400 else 22, 'http_status': status,
                'content_type': 'text/html' if body.startswith(b'<!') else 'application/octet-stream',
                'bytes_received': len(body)}
    return fetch


class ArchiveDownloadTests(unittest.TestCase):
    def run_download(self, root, fake, **options):
        with patch('download_archive.curl_fetch', side_effect=fake) as fetch:
            report = download(options.pop('url', URL), output=root / 'archive.zip',
                              report_path=root / 'report.json', **options)
        return report, fetch

    def test_valid_zip_and_expected_hash_use_one_request(self):
        with tempfile.TemporaryDirectory() as tmp:
            body = zip_bytes()
            report, fetch = self.run_download(Path(tmp), responses((body, 200, False)),
                                              expected_sha256=hashlib.sha256(body).hexdigest())
            self.assertTrue(report['validated'])
            self.assertEqual(fetch.call_count, 1)
            self.assertEqual(report['attempts'][0]['kind'], 'zip')
            self.assertFalse(fetch.call_args.args[2].exists())  # cookie jar destroyed

    def test_mediafire_landing_page_resolves_current_rar_url(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bodies = iter((b'<html><a id="downloadButton" href="https://download1648.mediafire.com/signed/game.rar">Download</a></html>',
                           b'Rar!\x1a\x07\x01\x00synthetic'))

            def fetch(url, output, cookies, referer=''):
                if url.startswith('https://www.mediafire.com/file/'):
                    self.assertEqual(referer, 'https://www.mediafire.com/')
                    self.assertNotIn('action=check', url)
                body = next(bodies)
                output.write_bytes(body)
                return {'curl_exit': 0, 'http_status': 200,
                        'content_type': 'text/html' if body.startswith(b'<') else 'application/octet-stream',
                        'bytes_received': len(body)}

            page = 'https://www.mediafire.com/file/wpqys0d8n6qsth0/Ravenfield-SteamRIP.com.rar/file?action=check'
            with patch('download_archive.curl_fetch', side_effect=fetch) as request, patch('download_archive.validate') as validate:
                report = download(page, output=root / 'archive.rar', report_path=root / 'report.json')
            self.assertTrue(report['validated'])
            self.assertEqual(request.call_count, 2)
            self.assertEqual([item['kind'] for item in report['attempts']], ['html', 'rar'])
            self.assertNotIn('signed/game.rar', (root / 'report.json').read_text())
            validate.assert_called_once()

    def test_drive_large_file_confirmation_form_is_followed_once_without_logging_token(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = 'https://drive.google.com/uc?export=download&id=fixture-id'
            page_body = (b'<!doctype html><html><body><form id="download-form" action="https://drive.usercontent.google.com/download">'
                         b'<input type="hidden" name="id" value="fixture-id">'
                         b'<input type="hidden" name="export" value="download">'
                         b'<input type="hidden" name="confirm" value="private-confirm-token">'
                         b'<input type="hidden" name="uuid" value="private-uuid"></form></body></html>')
            bodies = iter((page_body, zip_bytes()))

            def fetch(url, output, cookies, referer=''):
                body = next(bodies)
                if body == zip_bytes():
                    self.assertIn('confirm=private-confirm-token', url)
                    self.assertEqual(referer, source)
                output.write_bytes(body)
                return {'curl_exit': 0, 'http_status': 200,
                        'content_type': 'text/html' if body == page_body else 'application/zip',
                        'bytes_received': len(body)}

            with patch('download_archive.curl_fetch', side_effect=fetch) as request, patch('download_archive.validate'):
                report = download(source, output=root / 'archive.zip', report_path=root / 'report.json')
            self.assertTrue(report['validated'])
            self.assertEqual(request.call_count, 2)
            self.assertNotIn('private-confirm-token', (root / 'report.json').read_text())
            self.assertNotIn('private-uuid', (root / 'report.json').read_text())

    def test_drive_confirmation_form_must_match_file_and_google_hosts(self):
        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / 'page.html'
            source = 'https://drive.google.com/uc?export=download&id=fixture-id'
            page.write_text('<form id="download-form" action="https://evil.example/download">'
                            '<input type="hidden" name="id" value="fixture-id">'
                            '<input type="hidden" name="export" value="download">'
                            '<input type="hidden" name="confirm" value="token"></form>')
            self.assertEqual(drive_confirmation_url(page, source), '')
            page.write_text('<form id="download-form" action="https://drive.google.com/download">'
                            '<input type="hidden" name="id" value="different-id">'
                            '<input type="hidden" name="export" value="download">'
                            '<input type="hidden" name="confirm" value="token"></form>')
            self.assertEqual(drive_confirmation_url(page, source), '')

    def test_rar_signature_is_recognized_and_validated(self):
        with tempfile.TemporaryDirectory() as tmp:
            body = b'Rar!\x1a\x07\x01\x00fixture'
            with patch('download_archive.validate') as validate:
                report, _ = self.run_download(Path(tmp), responses((body, 200, False)))
            validate.assert_called_once()
            self.assertEqual(report['attempts'][0]['kind'], 'rar')
            self.assertTrue(report['validated'])

    def test_filebin_confirmation_cookie_retries_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            report, fetch = self.run_download(root, responses((WARNING, 200, True), (zip_bytes(), 200, False)))
            self.assertEqual(fetch.call_count, 2)
            self.assertEqual([a['kind'] for a in report['attempts']], ['html', 'zip'])
            saved = (root / 'report.json').read_text()
            for private in ('private-cookie-value', 'Proceed to download', URL):
                self.assertNotIn(private, saved)

    def test_html_without_expected_cookie_or_from_other_host_is_not_retried(self):
        cases = ((URL, False), ('https://example.invalid/archive.zip', True))
        for url, cookie in cases:
            with self.subTest(url=url), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                with patch('download_archive.curl_fetch', side_effect=responses((WARNING, 200, cookie))) as fetch:
                    with self.assertRaisesRegex(ArchiveDownloadError, 'not a readable ZIP'):
                        download(url, output=root / 'archive.zip', report_path=root / 'report.json')
                self.assertEqual(fetch.call_count, 1)
                self.assertFalse(json.loads((root / 'report.json').read_text())['validated'])

    def test_second_confirmation_response_fails_without_unbounded_retry(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch('download_archive.curl_fetch', side_effect=responses((WARNING, 200, True), (WARNING, 200, True))) as fetch:
                with self.assertRaises(ArchiveDownloadError):
                    download(URL, output=root / 'archive.zip', report_path=root / 'report.json')
            self.assertEqual(fetch.call_count, 2)

    def test_http_not_found_gives_refresh_hint_and_never_validates(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch('download_archive.curl_fetch', side_effect=responses((b'missing', 404, False))), \
                 patch('download_archive.validate') as validate:
                with self.assertRaisesRegex(ArchiveDownloadError, 'HTTP 404.*expired'):
                    download(URL, output=root / 'archive.zip', report_path=root / 'report.json')
                validate.assert_not_called()

    def test_non_zip_and_truncated_zip_are_rejected(self):
        for body in (b'7z\xbc\xaf\x27\x1cnot a ZIP', b'PK\x03\x04truncated'):
            with self.subTest(body=body), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                with self.assertRaisesRegex(ArchiveDownloadError, 'non-zip'):
                    self.run_download(root, responses((body, 200, False)))

    def test_sha_mismatch_and_unsafe_zip_are_rejected_before_extraction(self):
        for body, expected, message in ((zip_bytes(), '0' * 64, 'SHA-256 mismatch'),
                                        (zip_bytes('../escape.txt'), '', 'Unsafe archive path')):
            with self.subTest(message=message), tempfile.TemporaryDirectory() as tmp:
                with self.assertRaisesRegex(ArchiveDownloadError, message):
                    self.run_download(Path(tmp), responses((body, 200, False)), expected_sha256=expected)

    def test_invalid_url_or_hash_fail_before_networking(self):
        for url, expected in (('http://example.invalid/game.zip', ''), (URL, 'not-a-hash')):
            with self.subTest(url=url), patch('download_archive.curl_fetch') as fetch:
                with self.assertRaises(ArchiveDownloadError):
                    download(url, expected)
                fetch.assert_not_called()

    def test_cli_failure_is_an_annotation_without_a_traceback(self):
        from contextlib import redirect_stdout
        output = io.StringIO()
        with patch.dict(os.environ, {'ARCHIVE_URL': URL}, clear=True), \
             patch('download_archive.download', side_effect=ArchiveDownloadError('Invalid ZIP\nuse another URL')), \
             redirect_stdout(output):
            self.assertEqual(main(), 1)
        self.assertIn('::error::Invalid ZIP%0Ause another URL', output.getvalue())
        self.assertNotIn('Traceback', output.getvalue())

    def test_curl_uses_cookie_session_https_only_and_safe_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / 'archive.zip'
            archive.write_bytes(b'fixture')
            with patch('download_archive.subprocess.run', return_value=SimpleNamespace(
                    returncode=0, stdout='200\napplication/zip\n7\n', stderr='not retained')) as run:
                metadata = curl_fetch(URL, archive, root / 'cookies')
            args = run.call_args.args[0]
            self.assertIn('--cookie', args)
            self.assertIn('--cookie-jar', args)
            self.assertEqual(args[args.index('--proto') + 1], '=https')
            self.assertEqual(args[args.index('--proto-redir') + 1], '=https')
            self.assertNotIn('--insecure', args)
            self.assertEqual(metadata['http_status'], 200)
            self.assertNotIn('not retained', json.dumps(metadata))

    def test_archive_validation_precedes_unity_install_and_activation(self):
        text = (ROOT / '.github/workflows/build-apk.yml').read_text()
        self.assertLess(text.index('python3 scripts/download_archive.py'), text.index('uses: buildalon/unity-setup@v3'))
        self.assertLess(text.index('python3 scripts/download_archive.py'), text.index('uses: buildalon/activate-unity-license@v3'))
        self.assertIn('::error::7z could not extract the validated ZIP', text)


if __name__ == '__main__':
    unittest.main()
