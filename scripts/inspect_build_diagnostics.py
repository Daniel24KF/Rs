#!/usr/bin/env python3
"""Read only private build logs; expose bounded redacted excerpts as annotations."""
from collections import deque
from pathlib import Path
import re
import sys
from export_project import redact


def excerpts(root):
    for file in sorted(Path(root).rglob('*')):
        if not file.is_file() or file.suffix not in ('.log', '.txt'):
            continue
        # Only known build/launcher/Gradle logs; never recurse into recovered assets.
        if not re.search(r'unity-|Editor|gradle', file.name, re.I):
            continue
        tail, phases = deque(maxlen=65), deque(maxlen=25)
        with file.open(errors='replace') as stream:
            for line in stream:
                line = line.rstrip()[:1400]
                tail.append(line)
                if re.search(r'il2cpp|gradle|BuildPipeline|RF MOBILE|Build completed|Build failed|Exception|error:|serialization|ik_foot_R_0', line, re.I):
                    phases.append(line)
        yield file.name, redact('Phase markers:\n' + '\n'.join(phases) + '\nFinal log lines:\n' + '\n'.join(tail))[-22000:]


def main():
    for name, text in excerpts(sys.argv[1]):
        for offset in range(0, len(text), 2500):
            value = (name + ': ' + text[offset:offset + 2500]).replace('%', '%25').replace('\r', '%0D').replace('\n', '%0A')
            print('::notice::' + value, flush=True)


if __name__ == '__main__':
    main()
