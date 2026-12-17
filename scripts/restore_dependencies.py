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
VERSION = '5.0.0'
SHA512 = 'IyJsUDsGq+zuWpYEpuTdPavN+SH1XWqm2tK6scoSoAHHhmr1pt4BzJtKzlTlyO4dXC/Sndnf1+2j7Yb5s1+lnw=='
DLL = 'System.Runtime.CompilerServices.Unsafe.dll'
BASE = f'https://api.nuget.org/v3-flatcontainer/{PACKAGE}/{VERSION}/{PACKAGE}.{VERSION}.nupkg'
MAX_BYTES = 4 * 1024 * 1024


def fetch(url):
    with urllib.request.urlopen(url, timeout=120) as response:
        payload = response.read(MAX_BYTES + 1)
    if len(payload) > MAX_BYTES:
        raise ValueError('Dependency response exceeds size limit')
    return payload


def verified_package():
    expected = base64.b64decode(SHA512, validate=True)
    payload = fetch(BASE)
    if len(expected) != 64 or hashlib.sha512(payload).digest() != expected:
        raise ValueError('Official Unsafe NuGet package SHA-512 mismatch')
    return payload, expected


def restore(project):
    assets = Path(project) / 'Assets'
    if not assets.is_dir():
        raise ValueError('Project Assets directory is missing')
    if any(assets.rglob(DLL)) or any(assets.rglob('System.Runtime.CompilerServices.Unsafe.asmdef')):
        print('Unsafe runtime assembly already present; not installing a duplicate.')
        return False
    payload, expected = verified_package()
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        member = archive.getinfo('lib/netstandard2.0/' + DLL)
        if member.file_size > MAX_BYTES or member.is_dir():
            raise ValueError('Unexpected Unsafe assembly size/type')
        data = archive.read(member)
    output = assets / 'Plugins/RFMobileDependencies'
    output.mkdir(parents=True, exist_ok=True)
    (output / DLL).write_bytes(data)
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        for name in ('LICENSE.TXT', 'THIRD-PARTY-NOTICES.TXT'):
            if name in archive.namelist():
                info = archive.getinfo(name)
                if info.file_size > MAX_BYTES:
                    raise ValueError('Unexpected package license size')
                (output / name).write_bytes(archive.read(info))
    (output / 'unsafe-package.txt').write_text(
        f'{PACKAGE} {VERSION}\nSource: {BASE}\nSHA512: {base64.b64encode(expected).decode()}\n')
    print(f'Restored official {PACKAGE} {VERSION} netstandard2.0 assembly.')
    return True


def main():
    if os.getenv('GITHUB_ACTIONS') != 'true':
        raise SystemExit('Dependency download is restricted to the Actions runner.')
    parser = argparse.ArgumentParser()
    parser.add_argument('--project', type=Path, default=Path('unity_project'))
    args = parser.parse_args()
    try:
        restore(args.project)
    except Exception as error:
        message = f'{type(error).__name__}: {error}'[:1000]
        message = message.replace('%', '%25').replace('\r', '%0D').replace('\n', '%0A')
        print('::error::Pinned dependency restore failed: ' + message)
        raise SystemExit(1)


if __name__ == '__main__':
    main()
