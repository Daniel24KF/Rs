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
    if re.search(r'\b(?:extern|DllImport|NativeMethods|SteamAPI|SteamInput|SteamUGC)\b', mask):
        return False
    # DTO string properties may use managed UTF-8 conversion, not Steam calls.
    for match in re.finditer(r'\bInteropHelp\b', mask):
        if not re.match(r'InteropHelp\.(?:ByteArrayToStringUTF8|StringToByteArrayUTF8)\s*\(', mask[match.start():]):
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
    candidates, declarations, roots = {}, {}, set()
    for file in assets.rglob('*.cs'):
        if not file.resolve().is_relative_to(assets):
            continue
        source = file.read_text(encoding='utf-8-sig')
        if source.startswith(PREFIX) and source.endswith(SUFFIX):
            body = source[len(PREFIX):-len(SUFFIX)]
            if data_only(body):
                candidates[file] = body
                for name in re.findall(r'\b(?:struct|enum|interface|class)\s+(\w+)', code_mask(body)):
                    declarations[name] = file
        else:
            roots.update(re.findall(r'\b[A-Za-z_][A-Za-z_0-9]*\b', code_mask(source)))
    # Preserve only data used by the game/shim and its transitive data dependencies.
    # Unrelated networking DTOs must stay excluded with their native-dependent types.
    pending = list(roots & declarations.keys())
    visited = set()
    while pending:
        name = pending.pop()
        file = declarations[name]
        if file in visited:
            continue
        visited.add(file)
        body = candidates[file]
        tokens = set(re.findall(r'\b[A-Za-z_][A-Za-z_0-9]*\b', code_mask(body)))
        if 'CallbackIdentity' in tokens:
            tokens.add('CallbackIdentityAttribute')
        pending.extend(tokens & declarations.keys())
        file.write_text(body)
        kept.append(str(file.relative_to(project)))
        recovered.update(re.findall(r'\b(?:struct|enum)\s+(\w+)', code_mask(body)))
    codec_users = [file for file in visited if re.search(r'\bInteropHelp\.', code_mask(candidates[file]))]
    if codec_users:
        # Place the managed codec inside the recovered SDK's assembly boundary,
        # not Assembly-CSharp (the SDK must not depend on the game assembly).
        destination = sorted(codec_users)[0].parent / 'RFMobileManagedInteropHelp.cs'
        codec = Path(__file__).resolve().parent / 'support/SteamDataInterop.cs'
        destination.write_text(codec.read_text())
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
