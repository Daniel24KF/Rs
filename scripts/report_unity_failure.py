#!/usr/bin/env python3
"""Expose bounded, redacted diagnostic text through private Actions annotations."""
import argparse
from pathlib import Path
import re
from export_project import redact


def report(log):
    log = Path(log)
    if not log.is_file():
        return 'Unity did not create its requested log file.'
    errors, compiler, seen = [], [], set()
    # Prioritize distinct compiler messages, not import paths named *Exception.cs.
    # Bound retained memory, but scan the entire log so startup noise cannot hide CS errors.
    with log.open(errors='replace') as stream:
        for line in stream:
            match = re.search(r'error CS\d+:.*', line)
            if match and match.group() not in seen and len(compiler) < 30:
                seen.add(match.group())
                compiler.append(line.rstrip()[:1200])
            elif len(errors) < 8 and re.search(r'error:|exception:|fatal|failed|aborting|out of memory|no space|newer version', line, re.I):
                errors.append(line.rstrip()[:800])
    errors = compiler if compiler else errors
    with log.open('rb') as stream:
        stream.seek(max(0, log.stat().st_size - 4096))
        tail = stream.read(4096).decode('utf-8', errors='replace')
    return redact('Selected Unity errors:\n' + '\n'.join(errors) + '\nUnity log tail:\n' + tail)[:16000]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('log', type=Path)
    args = parser.parse_args()
    message = report(args.log)
    # Separate annotations stay readable through gh run watch's per-message truncation.
    for offset in range(0, len(message), 3000):
        part = message[offset:offset + 3000]
        part = part.replace('%', '%25').replace('\r', '%0D').replace('\n', '%0A')
        print('::error::Unity build failure diagnostics: ' + part)


if __name__ == '__main__':
    main()
