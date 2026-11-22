import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from validate_archive import detect_kind, validate, validate_native, validate_technical_listing
from download_archive import download

ENTRY = 'Path = Ravenfield/Game_Data/data\nSize = 4\nAttributes = A\nEncrypted = -\n\n'


class ContainerTests(unittest.TestCase):
    def test_signatures_not_filename_determine_format(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'misnamed.zip'
            for header, expected in ((b'Rar!\x1a\x07\x00', 'rar'), (b'Rar!\x1a\x07\x01\x00', 'rar'),
                                     (b'7z\xbc\xaf\x27\x1c', '7z')):
                with self.subTest(kind=expected):
                    path.write_bytes(header + b'synthetic fixture')
                    self.assertEqual(detect_kind(path), expected)
                    with patch('validate_archive.validate_native', return_value={'entries': 1, 'expanded_bytes': 4}):
                        self.assertEqual(validate(path)['format'], expected)

    def test_safe_file_and_directory_listing(self):
        text = 'Path = Ravenfield\nSize = 0\nFolder = +\nAttributes = D\n\n' + ENTRY
        self.assertEqual(validate_technical_listing(text), {'entries': 2, 'expanded_bytes': 4})

    def test_unsafe_paths_rejected_for_native_archives(self):
        for name in ('../escape', '/escape', '..\\escape', 'C:\\escape', 'name\tcontrol'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                validate_technical_listing(ENTRY.replace('Ravenfield/Game_Data/data', name))

    def test_links_encryption_special_files_and_oversize_rejected(self):
        entries = [ENTRY + 'Symbolic Link = target\n', ENTRY + 'Hard Link = target\n',
                   ENTRY.replace('Encrypted = -', 'Encrypted = +'),
                   ENTRY.replace('Attributes = A', 'Attributes = A lrwxrwxrwx'),
                   ENTRY.replace('Size = 4', 'Size = -1'),
                   ENTRY.replace('Size = 4', 'Size = ' + str(26 * 1024**3))]
        for entry in entries:
            # Link attributes belong to the same entry, not a fresh block.
            entry = entry.replace('\n\nSymbolic', '\nSymbolic').replace('\n\nHard', '\nHard')
            with self.subTest(entry=entry), self.assertRaises(ValueError):
                validate_technical_listing(entry)

    def test_ambiguous_listing_and_missing_sizes_fail_closed(self):
        for text in ('not metadata', 'Path = x\nSize = 1\nSize = 2\n', 'Path = x\n', ''):
            with self.subTest(text=text), self.assertRaises(ValueError):
                validate_technical_listing(text)

    def test_native_inspection_is_bounded_no_password_or_extraction(self):
        def inspect(args, **options):
            self.assertEqual(args[:6], ['7z', 'l', '-slt', '-ba', '-sccUTF-8', '--'])
            self.assertEqual(options['stdin'], subprocess.DEVNULL)
            self.assertEqual(options['timeout'], 120)
            options['stdout'].write(ENTRY)
            options['stdout'].flush()
            return SimpleNamespace(returncode=0)
        with patch('validate_archive.subprocess.run', side_effect=inspect):
            self.assertEqual(validate_native(Path('fixture.zip'))['expanded_bytes'], 4)
        with patch('validate_archive.subprocess.run', return_value=SimpleNamespace(returncode=2)):
            with self.assertRaisesRegex(ValueError, 'cannot read'):
                validate_native(Path('fixture.zip'))

    def test_downloader_accepts_safely_validated_mislabeled_rar(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            def fetch(url, output, cookies):
                output.write_bytes(b'Rar!\x1a\x07\x01\x00synthetic fixture')
                return {'curl_exit': 0, 'http_status': 200, 'content_type': 'application/octet-stream',
                        'bytes_received': output.stat().st_size}
            with patch('download_archive.curl_fetch', side_effect=fetch), \
                 patch('validate_archive.validate_native', return_value={'entries': 1, 'expanded_bytes': 4}):
                report = download('https://example.invalid/file.zip', output=root / 'file.zip', report_path=root / 'report.json')
            self.assertTrue(report['validated'])
            self.assertEqual(report['archive']['format'], 'rar')
            self.assertNotIn('Ravenfield/Game_Data', (root / 'report.json').read_text())


if __name__ == '__main__':
    unittest.main()
