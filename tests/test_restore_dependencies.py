import base64
import hashlib
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from restore_dependencies import DLL, restore


class RestoreDependencyTests(unittest.TestCase):
    def package(self):
        payload = io.BytesIO()
        with zipfile.ZipFile(payload, 'w') as archive:
            archive.writestr('lib/netstandard2.0/' + DLL, b'fixture-only-dll')
            archive.writestr('LICENSE.TXT', 'fixture license')
            archive.writestr('../../never-extracted', 'fixture')
        data = payload.getvalue()
        return data, base64.b64encode(hashlib.sha512(data).digest())

    def test_verified_dependency_install_and_idempotence(self):
        data, digest = self.package()
        with tempfile.TemporaryDirectory() as tmp:
            assets = Path(tmp, 'Assets')
            assets.mkdir()
            with patch('restore_dependencies.fetch', return_value=data), patch('restore_dependencies.SHA512', digest.decode()):
                self.assertTrue(restore(tmp))
            output = assets / 'Plugins/RFMobileDependencies'
            self.assertEqual((output / DLL).read_bytes(), b'fixture-only-dll')
            self.assertEqual((output / 'LICENSE.TXT').read_text(), 'fixture license')
            self.assertFalse(Path(tmp, 'never-extracted').exists())
            with patch('restore_dependencies.fetch') as fetch:
                self.assertFalse(restore(tmp))
                fetch.assert_not_called()

    def test_hash_mismatch_does_not_install(self):
        data, _ = self.package()
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, 'Assets').mkdir()
            with patch('restore_dependencies.fetch', return_value=data), patch('restore_dependencies.SHA512', base64.b64encode(bytes(64)).decode()), self.assertRaisesRegex(ValueError, 'SHA-512 mismatch'):
                restore(tmp)
            self.assertFalse(list(Path(tmp).rglob('*.dll')))
