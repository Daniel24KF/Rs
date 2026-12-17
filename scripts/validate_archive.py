#!/usr/bin/env python3
"""Reject unsafe paths, links and oversized ZIP/RAR archives before extraction."""
from pathlib import PurePosixPath
import stat
import subprocess
import sys
import zipfile


def safe_name(name):
    normalized = name.replace('\\', '/')
    parts = PurePosixPath(normalized)
    if parts.is_absolute() or '..' in parts.parts or ':' in normalized or '\x00' in normalized:
        raise ValueError('Unsafe archive path')


def validate(path):
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as archive:
            entries = archive.infolist()
            if len(entries) > 200000:
                raise ValueError('Archive contains too many entries.')
            total = 0
            for item in entries:
                safe_name(item.filename)
                if stat.S_ISLNK(item.external_attr >> 16):
                    raise ValueError('Archive symlinks are not allowed')
                total += item.file_size
    else:
        listing = subprocess.run(['7z', 'l', '-slt', str(path)], capture_output=True,
                                 text=True, timeout=300)
        if listing.returncode:
            raise ValueError('7z could not list/test the archive')
        entries = []
        blocks = listing.stdout.split('----------')[-1].split('\n\n')
        for block in blocks:
            fields = {}
            for line in block.splitlines():
                if ' = ' in line:
                    key, value = line.split(' = ', 1)
                    fields[key] = value
            if 'Path' not in fields or fields.get('Folder') == '+':
                continue
            entries.append(fields)
        if len(entries) > 200000:
            raise ValueError('Archive contains too many entries.')
        total = 0
        for entry in entries:
            safe_name(entry['Path'])
            if entry.get('Symbolic Link') or entry.get('Hard Link') or 'L' in entry.get('Attributes', ''):
                raise ValueError('Archive links are not allowed')
            try:
                total += int(entry.get('Size', '0'))
            except ValueError as error:
                raise ValueError('Archive contains an invalid size field') from error
        tested = subprocess.run(['7z', 't', '-y', str(path)], capture_output=True,
                               text=True, timeout=1800)
        if tested.returncode:
            raise ValueError('7z archive integrity test failed')
    if total > 25 * 1024**3:
        raise ValueError('Expanded archive exceeds the 25 GiB safety limit')
    if total == 0:
        raise ValueError('Empty game archive')
    print(f'Archive validated: {len(entries)} entries, {total // 1024**2} MiB expanded')


if __name__ == '__main__':
    validate(sys.argv[1])
