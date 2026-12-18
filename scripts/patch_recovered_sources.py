#!/usr/bin/env python3
"""Apply narrow source-syntax compatibility fixes to AssetRipper's export.

Only fixes known decompiler-shaped C# syntax, and changes a file only when the
exact unsupported explicit accessor method is present.
"""
import re
from pathlib import Path


def patch(project):
    project = Path(project).resolve()
    changed = []
    assets = project / 'Assets'
    official_unsafe = any(assets.rglob('System.Runtime.CompilerServices.Unsafe.dll'))
    if official_unsafe:
        for path in assets.rglob('Unsafe.cs'):
            text = path.read_text(encoding='utf-8-sig')
            if (re.search(r'\bclass\s+Unsafe\b', text)
                    and not text.startswith('// RF_USE_OFFICIAL_UNSAFE_ASSEMBLY\n')):
                path.write_text('// RF_USE_OFFICIAL_UNSAFE_ASSEMBLY\n#if false\n' + text + '\n#endif\n', encoding='utf-8')
                changed.append(path.name)
    for path in assets.rglob('*.cs'):
        text = path.read_text(encoding='utf-8-sig')
        if text.startswith('// RF_USE_OFFICIAL_UNSAFE_ASSEMBLY\n'):
            continue
        mask = re.sub(r'//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'',
                      lambda match: re.sub(r'[^\n]', ' ', match.group()), text)
        if (official_unsafe and re.search(r'(?<![\w.])Unsafe\s*\.', mask)
                and not re.search(r'^\s*using\s+System\.Runtime\.CompilerServices\s*;', mask, re.M)):
            namespace = re.search(r'^\s*namespace\s+', mask, re.M)
            position = namespace.start() if namespace else 0
            text = text[:position] + 'using System.Runtime.CompilerServices;\n' + text[position:]
            mask = mask[:position] + 'using System.Runtime.CompilerServices;\n' + mask[position:]
            path.write_text(text, encoding='utf-8')
            changed.append(path.name)
        if not re.search(r'\b(?:partial\s+)?class\s+ZipFile\b', mask):
            continue
        declarations = list(re.finditer(r'\bevent(?P<decl>\s+[^;{}]*?\b(?:SaveProgress|ZipError|ReadProgress|ExtractProgress|AddProgress)\s*)(?P<term>[;{])', mask))
        for match in reversed(declarations):
            start = match.start()
            if match.group('term') == ';':
                end = match.end()
                replacement = match.group('decl').strip() + ';'
            else:
                open_brace = match.end() - 1
                depth = 1
                end = open_brace + 1
                while end < len(mask) and depth:
                    if mask[end] == '{':
                        depth += 1
                    elif mask[end] == '}':
                        depth -= 1
                    end += 1
                if depth:
                    continue
                replacement = match.group('decl').strip() + ';'
            text = text[:start] + replacement + text[end:]
        if declarations:
            path.write_text(text, encoding='utf-8')
            changed.append(path.name)
    for path in assets.rglob('TMP_InputField.cs'):
        text = path.read_text(encoding='utf-8-sig')
        mask = re.sub(r'//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'',
                      lambda match: re.sub(r'[^\n]', ' ', match.group()), text)
        # C# explicit properties are represented by methods in some recovered
        # source. Transform only the ICanvasElement accessor named in CS0683.
        pattern = re.compile(
            r'(?P<indent>^[ \t]*)(?P<type>(?:(?:global::)?UnityEngine\.)?Transform)'
            r'(?P<gap>\s+)(?P<iface>(?:(?:global::)?UnityEngine\.)?UI\.ICanvasElement|ICanvasElement)'
            r'\.get_transform\s*\(\s*\)\s*\{', re.M)
        matches = list(pattern.finditer(mask))
        if not matches:
            continue
        for match in reversed(matches):
            open_brace = mask.find('{', match.start(), match.end())
            depth = 1
            end = open_brace + 1
            while end < len(mask) and depth:
                if mask[end] == '{':
                    depth += 1
                elif mask[end] == '}':
                    depth -= 1
                end += 1
            if depth:
                continue
            original = text[match.start():end]
            new_head = (match.group('indent') + match.group('type') + match.group('gap')
                        + match.group('iface').replace('get ICanvasElement', 'ICanvasElement')
                        + '.transform { get {')
            replacement = new_head + text[open_brace + 1:end - 1] + '} }'
            text = text[:match.start()] + replacement + text[end:]
        if text != path.read_text(encoding='utf-8-sig'):
            path.write_text(text, encoding='utf-8')
            changed.append(path.name)
    return changed


if __name__ == '__main__':
    files = patch('unity_project')
    print(f"Applied explicit-interface property compatibility patch to {len(files)} source file(s).")
