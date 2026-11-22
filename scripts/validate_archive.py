#!/usr/bin/env python3
"""Reject unsafe paths/symlinks and unexpectedly large ZIPs before invoking 7z."""
from pathlib import PurePosixPath
import stat
import sys
import zipfile


def validate(path):
    with zipfile.ZipFile(path) as archive:
        total = 0
        if len(archive.infolist()) > 200000:
            raise ValueError('Archive contains too many entries.')
        for item in archive.infolist():
            name = item.filename.replace('\\', '/')
            parts = PurePosixPath(name)
            if parts.is_absolute() or '..' in parts.parts or ':' in name or '\x00' in name:
                raise ValueError('Unsafe archive path')
            if stat.S_ISLNK(item.external_attr >> 16):
                raise ValueError('Archive symlinks are not allowed')
            total += item.file_size
        if total > 25 * 1024**3:
            raise ValueError('Expanded archive exceeds the 25 GiB safety limit')
        if total == 0:
            raise ValueError('Empty game archive')
        print(f'ZIP validated: {len(archive.infolist())} entries, {total // 1024**2} MiB expanded')


if __name__ == '__main__':
    validate(sys.argv[1])
