#!/usr/bin/env python3
"""Reject unsafe paths/symlinks and unexpectedly large ZIPs before invoking 7z."""
from pathlib import Path, PurePosixPath
import re
import subprocess
import tempfile
import stat
import sys
import zipfile


def check_path(name):
    name = name.replace('\\', '/')
    parts = PurePosixPath(name)
    if not name or parts.is_absolute() or '..' in parts.parts or ':' in name or any(ord(c) < 32 for c in name):
        raise ValueError('Unsafe archive path')


def detect_kind(path):
    if zipfile.is_zipfile(path):
        return 'zip'
    with Path(path).open('rb') as stream:
        sample = stream.read(65536)
    if sample.startswith((b'Rar!\x1a\x07\x00', b'Rar!\x1a\x07\x01\x00')):
        return 'rar'
    if sample.startswith(b"7z\xbc\xaf\x27\x1c"):
        return '7z'
    lower = sample.lower().lstrip()
    if lower.startswith((b'<!doctype html', b'<html')):
        return 'html'
    return 'non-zip'


def validate_technical_listing(text):
    """Fail closed on ambiguous 7z -slt -ba output before permitting extraction."""
    entries, current = [], {}
    for line in text.splitlines() + ['']:
        if not line.strip():
            if current:
                entries.append(current)
                current = {}
            continue
        if ' = ' not in line:
            raise ValueError('Unrecognized archive listing; refusing unsafe extraction.')
        key, value = line.split(' = ', 1)
        if not re.fullmatch(r'[A-Za-z][A-Za-z0-9 _-]*', key) or key in current:
            raise ValueError('Ambiguous archive listing; refusing unsafe extraction.')
        current[key] = value
        if len(entries) > 200000:
            raise ValueError('Archive contains too many entries.')
    if not entries or len(entries) > 200000:
        raise ValueError('Empty archive or too many archive entries.')
    total = 0
    for entry in entries:
        check_path(entry.get('Path', ''))
        if entry.get('Encrypted', '-').strip() != '-':
            raise ValueError('Encrypted archives are not supported.')
        for key in entry:
            if any(word in key.lower() for word in ('link', 'reparse', 'stream')) and entry[key] not in ('', '-'):
                raise ValueError('Archive links, reparse points and alternate streams are not allowed.')
        mode = re.search(r'(?:^|\s)([bclpsd-])[rwxstST-]{9}(?:\s|$)', entry.get('Attributes', ''))
        if mode and mode.group(1) not in ('d', '-'):
            raise ValueError('Archive special files are not allowed.')
        try:
            size = int(entry['Size'])
        except (KeyError, ValueError) as error:
            raise ValueError('Missing or invalid expanded archive entry size.') from error
        if size < 0:
            raise ValueError('Negative expanded archive entry size.')
        total += size
        if total > 25 * 1024**3:
            raise ValueError('Expanded archive exceeds the 25 GiB safety limit')
    if not total:
        raise ValueError('Empty game archive')
    return {'entries': len(entries), 'expanded_bytes': total}


def validate_native(path):
    with tempfile.TemporaryFile(mode='w+t', encoding='utf-8') as listing:
        try:
            result = subprocess.run(['7z', 'l', '-slt', '-ba', '-sccUTF-8', '--', str(Path(path).resolve())],
                                    stdout=listing, stderr=subprocess.DEVNULL,
                                    stdin=subprocess.DEVNULL, timeout=120)
        except (OSError, subprocess.TimeoutExpired) as error:
            raise ValueError('7z could not inspect the archive container within its limits.') from error
        if result.returncode:
            raise ValueError('7z cannot read this archive container. It may be incomplete, encrypted or unsupported.')
        listing.seek(0)
        text = listing.read(64 * 1024**2 + 1)
        if len(text) > 64 * 1024**2:
            raise ValueError('Archive metadata listing exceeds the safety limit.')
    return validate_technical_listing(text)


def validate(path):
    archive_kind = detect_kind(path)
    if archive_kind in ('rar', '7z'):
        summary = validate_native(path)
        print(f"::notice::Archive container is {archive_kind}, regardless of its filename; validated {summary['entries']} entries before 7z extraction.")
        return {'format': archive_kind, **summary}
    if archive_kind != 'zip':
        raise ValueError('Input is not a supported ZIP, RAR or 7z archive.')
    with zipfile.ZipFile(path) as archive:
        total = 0
        if len(archive.infolist()) > 200000:
            raise ValueError('Archive contains too many entries.')
        for item in archive.infolist():
            check_path(item.filename)
            if item.flag_bits & 1:
                raise ValueError('Encrypted archives are not supported.')
            if stat.S_ISLNK(item.external_attr >> 16):
                raise ValueError('Archive symlinks are not allowed')
            total += item.file_size
        if total > 25 * 1024**3:
            raise ValueError('Expanded archive exceeds the 25 GiB safety limit')
        if total == 0:
            raise ValueError('Empty game archive')
        print(f'ZIP validated: {len(archive.infolist())} entries, {total // 1024**2} MiB expanded')
        return {'format': 'zip', 'entries': len(archive.infolist()), 'expanded_bytes': total}


if __name__ == '__main__':
    validate(sys.argv[1])
