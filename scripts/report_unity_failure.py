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
    errors = []
    # Stream even huge import logs; never copy source or entire logs to annotations.
    with log.open(errors='replace') as stream:
        for line in stream:
            if re.search(r'error CS\d+|error:|exception|fatal|failed|aborting|out of memory|no space|newer version', line, re.I):
                errors.append(line.rstrip()[:1200])
                if len(errors) >= 18:
                    break
    with log.open('rb') as stream:
        stream.seek(max(0, log.stat().st_size - 4096))
        tail = stream.read(4096).decode('utf-8', errors='replace')
    return redact('Selected Unity errors:\n' + '\n'.join(errors) + '\nUnity log tail:\n' + tail)[:16000]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('log', type=Path)
    args = parser.parse_args()
    message = report(args.log)
    message = message.replace('%', '%25').replace('\r', '%0D').replace('\n', '%0A')
    print('::error::Unity build failure diagnostics: ' + message)


if __name__ == '__main__':
    main()
