#!/usr/bin/env python3
"""Delete only known scratch inputs after a successful export, preserving Unity/logs."""
from pathlib import Path
import shutil

SCRATCH_PATHS = (
    'work/Ravenfield.zip', 'work/assetripper.zip',
    'work/game', 'work/raw_build', 'raw_build',
    'work/export', 'work/assetripper',
)


def cleanup(root=Path('.')):
    root = Path(root).resolve()
    project = root / 'unity_project'
    if not (project / 'Assets').is_dir() or not (project / 'ProjectSettings').is_dir():
        raise ValueError('Refusing scratch cleanup: exported Unity project is missing.')
    project = project.resolve()
    # Validate all paths before deleting anything. Never follow scratch symlinks.
    for relative in SCRATCH_PATHS:
        target = root / relative
        if any((root / parent).is_symlink() for parent in Path(relative).parents):
            raise ValueError('Refusing scratch cleanup through a symlinked parent directory.')
        if not target.is_symlink() and (target.resolve() == project or target.resolve() in project.parents):
            raise ValueError('Refusing to delete the exported project through a scratch path.')
    removed = []
    for relative in SCRATCH_PATHS:
        target = root / relative
        if target.is_symlink() or target.is_file():
            target.unlink()
        elif target.is_dir():
            shutil.rmtree(target)
        else:
            continue
        removed.append(relative)
    print('Removed post-export scratch paths: ' + ', '.join(removed))
    return removed


if __name__ == '__main__':
    cleanup()
