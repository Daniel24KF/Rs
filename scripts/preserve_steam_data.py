#!/usr/bin/env python3
"""Preserve recovered Steam data definitions, never native Steam execution.

Patcher previously excluded all Steam SDK sources. Re-enable only data shapes
with no native calls; remove overlapping data definitions from our own shim.
"""
import json
from pathlib import Path
import re
from patch_project import code_mask, MARKER

PREFIX = MARKER + '#if !UNITY_ANDROID\n'
SUFFIX = '\n#endif\n'


def data_only(text):
    mask = code_mask(text)
    if not re.search(r'\bnamespace\s+Steamworks\b', mask):
        return False
    if re.search(r'\b(?:extern|DllImport|NativeMethods|InteropHelp|SteamAPI|SteamInput|SteamUGC)\b', mask):
        return False
    classes = re.findall(r'\bclass\s+(\w+)', mask)
    if any(name not in ('CallbackIdentityAttribute', 'Constants') for name in classes):
        return False
    return bool(classes or re.search(r'\b(?:struct|enum|interface)\s+\w+', mask))


def remove_own_type(text, name):
    mask = code_mask(text)
    pattern = r'\bpublic\s+(?:enum|struct)\s+' + re.escape(name) + r'\b[^{};]*\{'
    matches = list(re.finditer(pattern, mask))
    if len(matches) != 1:
        return text, False
    match = matches[0]
    depth = 1
    end = match.end()
    while end < len(mask) and depth:
        depth += (mask[end] == '{') - (mask[end] == '}')
        end += 1
    if depth:
        raise ValueError('Unbalanced own Steam shim data declaration')
    return text[:match.start()] + text[end:], True


def preserve(project=Path('unity_project'), report=Path('logs/steam-data-report.json')):
    project = Path(project).resolve()
    assets = project / 'Assets'
    shim = assets / 'Scripts/Mobile/SteamworksShim.cs'
    text = shim.read_text()
    kept, removed, recovered = [], [], set()
    for file in assets.rglob('*.cs'):
        if not file.resolve().is_relative_to(assets) or file == shim:
            continue
        source = file.read_text(encoding='utf-8-sig')
        if not (source.startswith(PREFIX) and source.endswith(SUFFIX)):
            continue
        body = source[len(PREFIX):-len(SUFFIX)]
        if not data_only(body):
            continue
        file.write_text(body)
        kept.append(str(file.relative_to(project)))
        recovered.update(re.findall(r'\b(?:struct|enum)\s+(\w+)', code_mask(body)))
    for name in sorted(recovered):
        text, changed = remove_own_type(text, name)
        if changed:
            removed.append(name)
    shim.write_text(text)
    report = Path(report)
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps({'preserved_data_sources': kept, 'removed_own_duplicate_types': removed,
        'note': 'Data definitions only. Native API implementation remains excluded; Steam remains unavailable on Android.'}, indent=2) + '\n')
    print(f'Preserved {len(kept)} recovered Steam data sources; removed {len(removed)} duplicate own shim definitions. Native Steam APIs remain unavailable.')
    return kept, removed


if __name__ == '__main__':
    preserve()
