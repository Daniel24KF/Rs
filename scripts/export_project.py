#!/usr/bin/env python3
"""Drive the verified AssetRipper 1.1.7 localhost HTTP interface, on Actions only."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request


def call(base, route, fields=None, timeout=3600):
    data = None if fields is None else urllib.parse.urlencode(fields).encode()
    try:
        with urllib.request.urlopen(base + route, data=data, timeout=timeout) as response:
            return response.read()
    except urllib.error.HTTPError as error:
        body = error.read(4096).decode('utf-8', errors='replace')
        raise RuntimeError(f'AssetRipper {route} returned HTTP {error.code}: {body}') from error
    except OSError as error:
        raise RuntimeError(f'AssetRipper {route} request failed: {error}') from error


def run():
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
                    raise RuntimeError(f'AssetRipper exited during startup with code {process.returncode}; see diagnostic tail.')
                try:
                    call(base, '/', timeout=2)
                    break
                except RuntimeError:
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
            # 1.1.7 unconditionally Directory.Delete(path, true) before exporting.
            # Create a fresh, empty staging path; never point that API at inputs.
            export_root.mkdir(parents=True, exist_ok=False)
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


def redact(text):
    for key, value in os.environ.items():
        if len(value) >= 4 and any(word in key.upper() for word in ('PASSWORD', 'TOKEN', 'SECRET', 'USERNAME')):
            text = text.replace(value, '[REDACTED]')
    return text


def main():
    try:
        run()
    except Exception as error:
        log = Path('logs/assetripper.log')
        tail = ''
        if log.is_file():
            with log.open('rb') as stream:
                stream.seek(max(0, log.stat().st_size - 4096))
                tail = stream.read(4096).decode('utf-8', errors='replace')
        message = redact(f'{type(error).__name__}: {error}')[:5000]
        if os.environ.get('RF_PRIVATE_DIAGNOSTICS', 'true') != 'true':
            message = 'Asset export failed; recovered log details are suppressed in public Actions.'
        tail = redact(tail)
        Path('logs').mkdir(exist_ok=True)
        Path('logs/export-failure.json').write_text(json.dumps({'error': message, 'diagnostic_tail': tail}, indent=2) + '\n')
        def annotation(text):
            return text.replace('%', '%25').replace('\r', '%0D').replace('\n', '%0A')
        print('::error::AssetRipper export failed: ' + annotation(message))
        if tail and os.environ.get('RF_PRIVATE_DIAGNOSTICS', 'true') == 'true':
            print('::error::AssetRipper diagnostic tail: ' + annotation(tail))
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
