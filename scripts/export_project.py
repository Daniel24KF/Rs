#!/usr/bin/env python3
"""Drive the verified AssetRipper 1.1.7 localhost HTTP interface, on Actions only."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
import urllib.parse
import urllib.request


def call(base, route, fields=None, timeout=3600):
    data = None if fields is None else urllib.parse.urlencode(fields).encode()
    with urllib.request.urlopen(base + route, data=data, timeout=timeout) as response:
        return response.read()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--binary', type=Path, required=True)
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--output', type=Path, default=Path('unity_project'))
    args = parser.parse_args()
    if args.output.exists():
        raise SystemExit('Output already exists; refusing to mix recovered projects.')
    Path('logs').mkdir(exist_ok=True)
    base = 'http://127.0.0.1:17891'
    with Path('logs/assetripper.log').open('w') as log:
        process = subprocess.Popen([str(args.binary.resolve()), '--port', '17891',
                                    '--launch-browser', 'false'], stdout=log, stderr=log,
                                   cwd=args.binary.resolve().parent)
        try:
            for _ in range(120):
                if process.poll() is not None:
                    raise RuntimeError('AssetRipper exited; see assetripper.log.')
                try:
                    call(base, '/', timeout=2)
                    break
                except OSError:
                    time.sleep(1)
            else:
                raise TimeoutError('AssetRipper did not start in 120 seconds.')
            # Real 1.1.7 form endpoints. No invented -i/-o CLI or no-animation flags.
            # Full Mono bodies, C# 8 for Unity 2020.3. Dummy PC shaders are replaced later.
            call(base, '/Settings/Update', {'ScriptExportMode': 'Decompiled',
                 'ScriptContentLevel': 'Level2', 'ScriptLanguageVersion': 'CSharp8_0',
                 'ShaderExportMode': 'Dummy'})
            call(base, '/LoadFolder', {'Path': str(args.input.resolve())})
            export_root = Path('work/export').resolve()
            # AssetRipper 1.1.7 deletes the target directory before recreating it.
            # Create it first or the HTTP command silently redirects without exporting.
            export_root.mkdir(parents=True, exist_ok=True)
            call(base, '/Export/UnityProject', {'Path': str(export_root)})
            candidates = [p.parent for p in export_root.rglob('Assets')
                          if p.is_dir() and (p.parent / 'ProjectSettings').is_dir()]
            if len(candidates) != 1:
                raise RuntimeError(f'Expected one exported project, found {len(candidates)}.')
            project = candidates[0]
            if not list((project / 'Assets').rglob('*.cs')):
                raise RuntimeError('No recovered C# source. IL2CPP data is not recoverable game logic.')
            shutil.move(str(project), args.output)
            version = args.output / 'ProjectSettings/ProjectVersion.txt'
            Path('logs/source-version.txt').write_text(version.read_text() if version.exists() else 'unknown')
            print('Export complete. Original Unity version saved in diagnostics.')
        finally:
            process.terminate()
            try:
                process.wait(timeout=20)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        # Surface a compact, path-free failure annotation: full AssetRipper logs
        # remain in the short-lived diagnostics artifact, not in public output.
        kind = type(error).__name__
        message = str(error).splitlines()[0][:300]
        Path('logs').mkdir(exist_ok=True)
        Path('logs/export-error.json').write_text(json.dumps(
            {'error_type': kind, 'message': message}, indent=2) + '\n')
        safe = f'{kind}: {message}'.replace('%', '%25').replace('\r', '%0D').replace('\n', '%0A')
        print(f'::error title=AssetRipper export failed::{safe}')
        raise
