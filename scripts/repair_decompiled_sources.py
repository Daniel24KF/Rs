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


def repair(project=Path('unity_project'), report=Path('logs/decompiler-repairs.json')):
    project = Path(project).resolve()
    changes = {}
    for relative, operation in ((ZIP, repair_zip), (TMP, repair_tmp)):
        file = (project / relative).resolve()
        if not file.is_relative_to(project / 'Assets') or not file.is_file():
            continue
        text = file.read_text(encoding='utf-8-sig')
        updated, count = operation(text)
        if count:
            file.write_text(updated)
            changes[relative] = count
    report = Path(report)
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps({'repairs': changes, 'note': 'Only inspected explicit event backing-field and ICanvasElement accessor shapes are repaired.'}, indent=2) + '\n')
    print(f'Applied {sum(changes.values())} inspected decompiler syntax repairs.')
    return changes


if __name__ == '__main__':
    repair()
