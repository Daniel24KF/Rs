#!/usr/bin/env python3
"""Repair only source shapes inspected in private compiler diagnostics.

Keep method bodies, event accessors, backing delegates and serialized types intact.
Unknown decompiler shapes are left as compiler errors, never stubbed out.
"""
import json
from pathlib import Path
import re
from patch_project import code_mask

ZIP = 'Assets/Scripts/Pathfinding.Ionic.Zip.Reduced/Pathfinding/Ionic/Zip/ZipFile.cs'
TMP = 'Assets/Scripts/Unity.TextMeshPro/TMPro/TMP_InputField.cs'
UNSAFE = 'Assets/Scripts/Unity.Burst.Unsafe/Unity/Burst/Unsafe.cs'
TILE = 'Assets/Scripts/AstarPathfindingProject/Pathfinding/Util/TileHandler.cs'
EVENTS = ('ZipError', 'SaveProgress', 'ReadProgress', 'ExtractProgress', 'AddProgress')


def repair_zip(text):
    mask = code_mask(text)
    edits = []
    for name in EVENTS:
        # Require the real explicit event and its existing backing delegate.
        if not re.search(r'\bevent\s+EventHandler<\w+>\s+' + name + r'\s*\{', mask):
            continue
        if not re.search(r'\bEventHandler<\w+>\s+m_' + name + r'\s*;', mask):
            continue
        if not re.search(r'Interlocked\.CompareExchange\(ref\s+this\.m_' + name + r'\b', mask):
            continue
        for match in re.finditer(r'\bthis\.' + name + r'\b(?!\s*[+-]=)', mask):
            edits.append((match.start(), match.end(), 'this.m_' + name))
    # Inspected static factory assigns the new instance's delegate directly.
    if re.search(r'\bEventHandler<ReadProgressEventArgs>\s+m_ReadProgress\s*;', mask):
        for match in re.finditer(r'\bzipFile\.ReadProgress(?=\s*=\s*readProgress\s*;)', mask):
            edits.append((match.start(), match.end(), 'zipFile.m_ReadProgress'))
    for start, end, replacement in sorted(edits, reverse=True):
        text = text[:start] + replacement + text[end:]
    return text, len(edits)


def repair_tmp(text):
    mask = code_mask(text)
    pattern = r'\[SpecialName\]\s*Transform\s+ICanvasElement\.get_transform\(\)\s*\{\s*return\s+base\.transform;\s*\}'
    matches = list(re.finditer(pattern, mask))
    if len(matches) != 1:
        return text, 0
    match = matches[0]
    return (text[:match.start()] + 'Transform ICanvasElement.transform { get { return base.transform; } }' + text[match.end():], 1)


def repair_unsafe(text):
    # These exact signatures/bodies were inspected in run #16. Delegate to the
    # official Unsafe implementation already used by neighboring wrapper methods.
    shapes = (
        (r'(public\s+unsafe\s+static\s+ref\s+T\s+AsRef<T>\(void\* source\)\s*\{\s*)return ref \*\(T\*\)source;',
         'return ref System.Runtime.CompilerServices.Unsafe.AsRef<T>(source);'),
        (r'(public\s+static\s+ref\s+T\s+AsRef<T>\(in T source\)\s*\{\s*)return ref source;',
         'return ref System.Runtime.CompilerServices.Unsafe.AsRef(in source);'),
        (r'(public\s+static\s+ref\s+T\s+Unbox<T>\(object box\) where T : struct\s*\{\s*)return ref \(T\)box;',
         'return ref System.Runtime.CompilerServices.Unsafe.Unbox<T>(box);'),
    )
    count = 0
    for pattern, replacement in shapes:
        matches = list(re.finditer(pattern, code_mask(text)))
        if len(matches) != 1:
            continue
        match = matches[0]
        text = text[:match.start()] + text[match.start():match.end(1)] + replacement + text[match.end():]
        count += 1
    return text, count


def repair_tile(text, int3_source):
    # CS0030 in run #19: C# will not chain Vector2 -> Vector3 -> Int3 user
    # conversions in a single cast. Keep the recovered fixed-point operator.
    if not re.search(r'operator\s+Int3\s*\(\s*(?:UnityEngine\.)?Vector3\s+\w+\s*\)', code_mask(int3_source)):
        return text, 0
    pattern = r'new Int2\(\(\(Int3\)vector\)\.x,\s*\(\(Int3\)vector\)\.y\)'
    matches = list(re.finditer(pattern, code_mask(text)))
    if len(matches) != 1:
        return text, 0
    match = matches[0]
    replacement = 'new Int2(((Int3)(Vector3)vector).x, ((Int3)(Vector3)vector).y)'
    return text[:match.start()] + replacement + text[match.end():], 1


def repair_hash(text, seed, method='GetHashCode'):
    mask = code_mask(text)
    pattern = r'public\s+(?:override\s+)?int\s+' + re.escape(method) + r'\(\)\s*\{\s*return\s+([^;]+);\s*\}'
    matches = list(re.finditer(pattern, mask))
    if len(matches) != 1:
        return text, 0
    match = matches[0]
    expression = match.group(1)
    if expression.strip().startswith('unchecked') or str(seed) not in expression or '* -1521134295' not in expression:
        return text, 0
    start, end = match.span(1)
    return text[:start] + 'unchecked(' + text[start:end] + ')' + text[end:], 1


def repair(project=Path('unity_project'), report=Path('logs/decompiler-repairs.json')):
    project = Path(project).resolve()
    changes = {}
    for relative, operation in ((ZIP, repair_zip), (TMP, repair_tmp), (UNSAFE, repair_unsafe)):
        file = (project / relative).resolve()
        if not file.is_relative_to(project / 'Assets') or not file.is_file():
            continue
        text = file.read_text(encoding='utf-8-sig')
        updated, count = operation(text)
        if count:
            file.write_text(updated)
            changes[relative] = count
    tile = (project / TILE).resolve()
    astar = project / 'Assets/Scripts/AstarPathfindingProject'
    if tile.is_relative_to(astar) and tile.is_file():
        int3_files = [file for file in astar.rglob('Int3.cs') if file.resolve().is_relative_to(astar)]
        if len(int3_files) == 1:
            text = tile.read_text(encoding='utf-8-sig')
            updated, count = repair_tile(text, int3_files[0].read_text(encoding='utf-8-sig'))
            if count:
                tile.write_text(updated)
                changes[TILE] = count
    # Exact file/seed pairs inspected in runs #23 and #24; no blanket rewrites.
    hashes = (
        ('MapEditor/TextureAsset.cs', 1120554560),
        ('MapEditor/PrefabAsset.cs', -710470044),
        ('MapEditor/AudioAsset.cs', 876241793),
        ('MapEditor/BiomeAsset.cs', 1825854281),
        ('MapEditor/BiomeTerrainSettings.cs', 575893102),
        ('MapEditor/CircleRenderer.cs', -370766270),
        ('Lua/ObjectCache.cs', 1781202625),
        ('MoonSharp/Interpreter/Interop/CustomConvertersCollection.cs', -1781160927),
    )
    hashes += (
        ('MapEditor/ContentSizeProvider.cs', -1486773009),
        ('MapEditor/FuzzySearch.cs', 1841149249),
        ('MapEditor/MaterialAsset.cs', 1120554560),
        ('MapEditor/MeLadderRenderer.cs', 1584462887),
        ('MapEditor/MePathfindingLinkRenderer.cs', 1584462887),
    )
    for relative, seed in hashes:
        file = project / 'Assets/Scripts/Assembly-CSharp' / relative
        if file.is_file() and file.resolve().is_relative_to(project / 'Assets'):
            text = file.read_text(encoding='utf-8-sig')
            method = 'CircleHashCode' if relative in ('MapEditor/MeLadderRenderer.cs', 'MapEditor/MePathfindingLinkRenderer.cs') else 'GetHashCode'
            updated, count = repair_hash(text, seed, method)
            if count:
                file.write_text(updated)
                changes[str(file.relative_to(project))] = count
    report = Path(report)
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps({'repairs': changes, 'note': 'Only inspected explicit event, ICanvasElement accessor, and Unsafe forwarding shapes are repaired.'}, indent=2) + '\n')
    print(f'Applied {sum(changes.values())} inspected decompiler syntax repairs.')
    return changes


if __name__ == '__main__':
    repair()
