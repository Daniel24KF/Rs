#!/usr/bin/env python3
"""Bounded progress telemetry: process names/CPU/RSS only, never arguments or env."""
import argparse
from collections import deque
from datetime import datetime, timezone
import os
from pathlib import Path
import time


def descendants(parent):
    rows = {}
    for file in Path('/proc').glob('[0-9]*/stat'):
        try:
            text = file.read_text()
            left, right = text.index('('), text.rindex(')')
            fields = text[right + 2:].split()
            pid = int(file.parent.name)
            rows[pid] = (int(fields[1]), text[left + 1:right],
                         (int(fields[11]) + int(fields[12])) / os.sysconf('SC_CLK_TCK'),
                         int(fields[21]) * os.sysconf('SC_PAGE_SIZE') // (1024 * 1024))
        except (OSError, ValueError, IndexError):
            continue
    selected, queue = [], deque([parent])
    visited = set()
    while queue:
        pid = queue.popleft()
        if pid in visited:
            continue
        visited.add(pid)
        if pid in rows and pid != os.getpid():
            selected.append((pid, *rows[pid][1:]))
        queue.extend(child for child, row in rows.items() if row[0] == pid)
    return sorted(selected, key=lambda row: row[3], reverse=True)[:8]


def heartbeat(pid, logs):
    stamp = datetime.now(timezone.utc).isoformat(timespec='seconds')
    rows = descendants(pid)
    processes = '; '.join(f'{name[:30]} pid={child} cpu_s={cpu:.1f} rss_MiB={rss}'
                          for child, name, cpu, rss in rows)
    ages = []
    for file in logs:
        try:
            stat = file.stat()
            ages.append(f'{file.name}: bytes={stat.st_size} age_s={int(time.time() - stat.st_mtime)}')
        except OSError:
            continue
    # MemAvailable/SwapFree are useful when the runner swaps during imports/IL2CPP.
    memory = []
    for line in Path('/proc/meminfo').read_text().splitlines():
        if line.startswith(('MemAvailable:', 'SwapFree:')):
            memory.append(line)
    return f'BUILD HEARTBEAT {stamp} | {processes} | {"; ".join(ages)} | {"; ".join(memory)}'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--pid', type=int, required=True)
    parser.add_argument('--interval', type=int, default=60)
    parser.add_argument('--log', type=Path, action='append', default=[])
    args = parser.parse_args()
    output = Path('logs/build-progress.log')
    output.parent.mkdir(exist_ok=True, parents=True)
    while Path(f'/proc/{args.pid}').exists():
        line = heartbeat(args.pid, args.log)
        print(line, flush=True)
        with output.open('a') as stream:
            stream.write(line + '\n')
        time.sleep(max(1, args.interval))


if __name__ == '__main__':
    main()
