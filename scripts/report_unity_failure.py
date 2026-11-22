#!/usr/bin/env python3
"""Expose bounded, redacted diagnostic text through private Actions annotations."""
import argparse
import os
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


def source_context(log, project=Path('unity_project')):
    """Bounded private context for real CS errors; never follow paths outside Assets."""
    project = Path(project).resolve()
    assets = (project / 'Assets').resolve()
    contexts, seen, per_file = [], set(), {}
    if not Path(log).is_file():
        return contexts
    with Path(log).open(errors='replace') as stream:
        for line in stream:
            match = re.search(r'(Assets/[^\r\n]+?\.cs)\((\d+),\d+\): error CS\d+:', line)
            if not match:
                continue
            relative, number = match.group(1), int(match.group(2))
            file = (project / relative).resolve()
            if not file.is_relative_to(assets) or not file.is_file() or (relative, number) in seen:
                continue
            seen.add((relative, number))
            if len(contexts) >= 15 or per_file.get(relative, 0) >= 4 or file.stat().st_size > 4 * 1024 * 1024:
                continue
            per_file[relative] = per_file.get(relative, 0) + 1
            lines = file.read_text(errors='replace').splitlines()
            selected = set(range(max(0, number - 10), min(len(lines), number + 9)))
            # CS0079 often needs the explicit event accessor and its backing field.
            event = re.search(r"event '[^']+\.([A-Za-z_][A-Za-z_0-9]*)'", line)
            if event:
                for index, text in enumerate(lines):
                    if re.search(r'\bevent\b.*\b' + re.escape(event.group(1)) + r'\b', text):
                        selected.update(range(max(0, index - 4), min(len(lines), index + 35)))
                        break
            snippet = relative + '\n' + '\n'.join(f'{i + 1}: {lines[i]}' for i in sorted(selected))
            contexts.append(redact(snippet)[:7000])
    return contexts


def emit(prefix, message):
    for offset in range(0, len(message), 3000):
        part = message[offset:offset + 3000]
        part = part.replace('%', '%25').replace('\r', '%0D').replace('\n', '%0A')
        print('::error::' + prefix + part)


def main():
    if os.environ.get('RF_PRIVATE_DIAGNOSTICS', 'true') != 'true':
        print('::error::Unity build failed. Recovered source/log excerpts are suppressed in public Actions.')
        return
    parser = argparse.ArgumentParser()
    parser.add_argument('log', type=Path)
    args = parser.parse_args()
    # Separate annotations stay readable through gh run watch's per-message truncation.
    emit('Unity build failure diagnostics: ', report(args.log))
    for context in source_context(args.log):
        emit('Unity compiler source context: ', context)


if __name__ == '__main__':
    main()
