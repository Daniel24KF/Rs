#!/usr/bin/env python3
"""One bounded retry: qualify known ambiguous Unity Object static calls only.
Never generate missing game APIs or remove erroring methods. Unknown errors fail.
"""
import argparse
import json
from pathlib import Path
import re
from patch_project import code_mask


def fix(project, logs):
    project = Path(project).resolve()
    diagnostics = []
    changed = []
    candidates = set()
    vector2_int3 = set()
    for log in Path(logs).rglob('*'):
        if not log.is_file() or log.suffix.lower() not in ('.log', '.txt'):
            continue
        for line in log.read_text(errors='replace').splitlines():
            if re.search(r'\berror (?:CS\d+|:)', line):
                diagnostics.append(line[:3000])
            match = re.search(r'(Assets/.*?\.cs)\((\d+),\d+\): error CS0104:', line)
            if match and 'UnityEngine.Object' in line and ('System.Object' in line or "'object'" in line):
                candidates.add((match[1], int(match[2])))
            match = re.search(r'(Assets/.*?\.cs)\((\d+),(\d+)\): error CS0030: Cannot convert type [\'\"]UnityEngine\.Vector2[\'\"] to [\'\"]Pathfinding\.Int3[\'\"]', line)
            if match:
                vector2_int3.add((match[1], int(match[2]), int(match[3])))
    for relative, line_number in sorted(candidates):
        file = (project / relative).resolve()
        if not file.is_relative_to(project) or not file.is_file():
            continue
        text = file.read_text()
        lines = text.splitlines(keepends=True)
        if line_number < 1 or line_number > len(lines):
            continue
        offsets = [m.start() for m in re.finditer('\n', text)]
        start = 0 if line_number == 1 else offsets[line_number - 2] + 1
        end = start + len(lines[line_number - 1])
        mask = code_mask(text)[start:end]
        matches = list(re.finditer(r'(?<![\w.:])Object(?=\s*\.\s*(?:Destroy|DestroyImmediate|Instantiate|FindObjectOfType|FindObjectsOfType|DontDestroyOnLoad)\s*(?:<|\())', mask))
        for match in reversed(matches):
            text = text[:start + match.start()] + 'UnityEngine.Object' + text[start + match.end():]
        if matches:
            file.write_text(text)
            changed.append(f'{relative}:{line_number}')
    by_line = {}
    for relative, line_number, column in vector2_int3:
        by_line.setdefault((relative, line_number), set()).add(column)
    for (relative, line_number), columns in sorted(by_line.items()):
        file = (project / relative).resolve()
        if not file.is_relative_to(project) or not file.is_file():
            continue
        text = file.read_text()
        lines = text.splitlines(keepends=True)
        if line_number < 1 or line_number > len(lines):
            continue
        line = lines[line_number - 1]
        mask = code_mask(line)
        casts = list(re.finditer(r'\(\s*(?:(?:global::)?Pathfinding\s*\.\s*)?Int3\s*\)', mask))
        if not casts:
            continue
        selected = set()
        for column in columns:
            target_index = min(range(len(casts)), key=lambda index: abs(casts[index].start() - (column - 1)))
            if abs(casts[target_index].start() - (column - 1)) <= 120:
                selected.add(target_index)
        replacements = []
        for index in selected:
            cast = casts[index]
            operand_start = cast.end()
            while operand_start < len(mask) and mask[operand_start].isspace():
                operand_start += 1
            operand_end = operand_start
            parens = brackets = braces = 0
            while operand_end < len(mask):
                char = mask[operand_end]
                if char == '(':
                    parens += 1
                elif char == ')':
                    if parens == brackets == braces == 0:
                        break
                    parens -= 1
                elif char == '[':
                    brackets += 1
                elif char == ']':
                    if brackets == 0:
                        break
                    brackets -= 1
                elif char == '{':
                    braces += 1
                elif char == '}':
                    if braces == 0:
                        break
                    braces -= 1
                elif char in ',;?:' and parens == brackets == braces == 0:
                    break
                operand_end += 1
            operand = line[operand_start:operand_end].strip()
            if not operand:
                continue
            replacements.append((cast.start(), operand_end,
                                 f'new Pathfinding.Int3((UnityEngine.Vector3)({operand}))'))
        for start, end, replacement in sorted(replacements, reverse=True):
            line = line[:start] + replacement + line[end:]
        if replacements:
            lines[line_number - 1] = line
            file.write_text(''.join(lines))
            changed.append(f'{relative}:{line_number}')
    return {'changed': sorted(set(changed)), 'compiler_errors': diagnostics,
            'note': 'Only known Object static-call ambiguity is auto-fixed. Other errors require manual porting.'}


def compiler_contexts(project, lines):
    """Classify failing event expressions without emitting any source text."""
    project = Path(project).resolve()
    contexts = []
    for line in lines:
        match = re.search(r'Assets/(.*?\.cs)\((\d+),(\d+)\): error CS0079: The event [\'\"](?:[^\'\"]*?\.)?(\w+)[\'\"]', line)
        if not match:
            conversion = re.search(r'Assets/(.*?\.cs)\((\d+),(\d+)\): error CS0030:', line)
            if not conversion:
                continue
            relative, line_number, column = conversion.groups()
            source = (project / 'Assets' / relative).resolve()
            if not source.is_relative_to(project) or not source.is_file():
                continue
            source_lines = source.read_text(errors='replace').splitlines()
            number = int(line_number)
            if number < 1 or number > len(source_lines):
                continue
            code = code_mask(source_lines[number - 1])
            position = min(max(int(column) - 1, 0), len(code))
            window = code[max(0, position - 45):min(len(code), position + 45)]
            keywords = {'new', 'return', 'if', 'else', 'throw', 'out', 'ref', 'in', 'var', 'is', 'as', 'true', 'false', 'null', 'await', 'checked', 'unchecked', 'Vector2', 'Vector3', 'Int2', 'Int3', 'Transform', 'Pathfinding', 'UnityEngine', 'x', 'y', 'z'}
            shape = re.sub(r'[A-Za-z_][A-Za-z_0-9]*', lambda token: token.group() if token.group() in keywords else 'ID', window)
            shape = re.sub(r'\d+(?:\.\d+)?', 'N', shape)
            contexts.append(f'{source.name}:{number}:{column}: conversion expression shape={" ".join(shape.split())[:160]}')
            continue
        relative, line_number, column, member = match.groups()
        source = (project / 'Assets' / relative).resolve()
        if not source.is_relative_to(project) or not source.is_file():
            continue
        lines_in_source = source.read_text(errors='replace').splitlines()
        number = int(line_number)
        if number < 1 or number > len(lines_in_source):
            continue
        expression = code_mask(lines_in_source[number - 1])
        if re.search(r'\b' + re.escape(member) + r'\s*(?:\?\.)?\s*(?:Invoke\s*\()?\s*\(', expression):
            kind = 'invoke'
        elif re.search(r'\b' + re.escape(member) + r'\s*(?:!=|==)\s*null', expression):
            kind = 'null-check'
        elif re.search(r'\b' + re.escape(member) + r'\s*(?:\+=|-=)', expression):
            kind = 'subscribe'
        else:
            kind = 'other-access'
        contexts.append(f'{source.name}:{number}: event {member} expression={kind}')
    return sorted(set(contexts))


def public_diagnostics(lines):
    """Return concise path-free compiler messages for GitHub annotations."""
    result = []
    for line in lines:
        match = re.search(r'(?:(?:Assets/)?([^/\\\s]+\.cs)\((\d+),\d+\):\s*)?error (CS\d+): (.*)', line)
        if not match:
            continue
        location = f'{match.group(1)}:{match.group(2)}: ' if match.group(1) else ''
        message = match.group(4).split(' [', 1)[0].strip()
        message = message.replace('%', '%25').replace('\r', '%0D').replace('\n', '%0A')[:500]
        result.append(f'{location}{match.group(3)}: {message}')
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--project', default='unity_project')
    parser.add_argument('--logs', default='logs')
    parser.add_argument('--report-only', action='store_true', help='Summarize compiler errors without modifying sources')
    args = parser.parse_args()
    if args.report_only:
        diagnostics = []
        for log in Path(args.logs).rglob('*'):
            if log.is_file() and log.suffix.lower() in ('.log', '.txt'):
                diagnostics.extend(line[:3000] for line in log.read_text(errors='replace').splitlines()
                                   if re.search(r'\berror (?:CS\d+|:)', line))
        report = {'changed': [], 'compiler_errors': diagnostics,
                  'note': 'Report-only mode; no source files modified.'}
    else:
        report = fix(args.project, args.logs)
    Path(args.logs).mkdir(exist_ok=True, parents=True)
    Path(args.logs, 'compiler-report.json').write_text(json.dumps(report, indent=2) + '\n')
    contexts = compiler_contexts(args.project, report['compiler_errors'])
    for context in contexts[:20]:
        print(f'::notice title=Compiler event context::{context}')
    summaries = public_diagnostics(report['compiler_errors'])
    if summaries:
        print(f'::notice::Unity reported {len(summaries)} compiler error(s); concise diagnostics follow.')
        for summary in summaries[:20]:
            print(f'::error title=Unity compiler diagnostic::{summary}')
    output = f"changed={'true' if report['changed'] else 'false'}\n"
    import os
    if os.getenv('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'], 'a') as stream:
            stream.write(output)
    print(output, end='')


if __name__ == '__main__':
    main()
