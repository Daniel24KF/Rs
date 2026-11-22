#!/usr/bin/env python3
"""Restore a pinned official runtime dependency on the Actions runner only."""
import argparse
import base64
import hashlib
import io
import os
from pathlib import Path
import urllib.request
import zipfile

PACKAGE = 'system.runtime.compilerservices.unsafe'
VERSION = '4.7.1'
DLL = 'System.Runtime.CompilerServices.Unsafe.dll'
BASE = f'https://api.nuget.org/v3-flatcontainer/{PACKAGE}/{VERSION}/{PACKAGE}.{VERSION}.nupkg'
MAX_BYTES = 4 * 1024 * 1024


def fetch(url):
    with urllib.request.urlopen(url, timeout=120) as response:
        payload = response.read(MAX_BYTES + 1)
    if len(payload) > MAX_BYTES:
        raise ValueError('Dependency response exceeds size limit')
    return payload


def restore(project):
    assets = Path(project) / 'Assets'
    if not assets.is_dir():
        raise ValueError('Project Assets directory is missing')
    # Do not duplicate a recovered binary or type implementation.
    if any(assets.rglob(DLL)) or any(assets.rglob('System.Runtime.CompilerServices.Unsafe.asmdef')):
        print('Unsafe runtime assembly already present; not installing a duplicate.')
        return False
    expected = base64.b64decode(fetch(BASE + '.sha512').strip(), validate=True)
    payload = fetch(BASE)
    if len(expected) != 64 or hashlib.sha512(payload).digest() != expected:
        raise ValueError('Official Unsafe NuGet package SHA-512 mismatch')
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        member = archive.getinfo('lib/netstandard2.0/' + DLL)
        if member.file_size > MAX_BYTES or member.is_dir():
            raise ValueError('Unexpected Unsafe assembly size/type')
        data = archive.read(member)
    output = assets / 'Plugins/RFMobileDependencies'
    output.mkdir(parents=True, exist_ok=True)
    (output / DLL).write_bytes(data)
    # Preserve upstream license and provenance in the private recovered project.
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        for name in ('LICENSE.TXT', 'THIRD-PARTY-NOTICES.TXT'):
            if name in archive.namelist():
                info = archive.getinfo(name)
                if info.file_size > MAX_BYTES:
                    raise ValueError('Unexpected package license size')
                (output / name).write_bytes(archive.read(info))
    (output / 'unsafe-package.txt').write_text(f'{PACKAGE} {VERSION}\nSource: {BASE}\nSHA512: {base64.b64encode(expected).decode()}\n')
    print(f'Restored official {PACKAGE} {VERSION} netstandard2.0 assembly.')
    return True


def main():
    if os.getenv('GITHUB_ACTIONS') != 'true':
        raise SystemExit('Dependency download is restricted to the Actions runner.')
    parser = argparse.ArgumentParser()
    parser.add_argument('--project', type=Path, default=Path('unity_project'))
    args = parser.parse_args()
    restore(args.project)


if __name__ == '__main__':
    main()
