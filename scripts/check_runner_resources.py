#!/usr/bin/env python3
"""Fail early with actionable GitHub annotations; never silently lower RAM limits."""
import argparse
import json
import math
import os
from pathlib import Path
import shutil


def evaluate_resources(minimum_ram_gib, ram_gib, disk_gib):
    if not math.isfinite(minimum_ram_gib) or not 2 <= minimum_ram_gib <= 128:
        raise ValueError('RAM threshold must be a finite number between 2 and 128 GiB.')
    errors = []
    if ram_gib < minimum_ram_gib:
        errors.append(f'Insufficient RAM: actual={ram_gib:.2f} GiB, required={minimum_ram_gib:.2f} GiB. '
                      'Select a larger runner_label. Disk cleanup does not increase RAM; '
                      'the configured threshold has not been lowered.')
    if disk_gib < 45:
        errors.append(f'Insufficient disk: actual={disk_gib:.2f} GiB free, required=45.00 GiB '
                      'for archive, export, host Unity installation and APK.')
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--minimum-ram-gib', default='14')
    args = parser.parse_args()
    try:
        minimum = float(args.minimum_ram_gib)
        ram = os.sysconf('SC_PHYS_PAGES') * os.sysconf('SC_PAGE_SIZE') / 1024**3
        disk = shutil.disk_usage('.').free / 1024**3
        errors = evaluate_resources(minimum, ram, disk)
    except (ValueError, OSError) as error:
        # Avoid including arbitrary user input in workflow command payloads.
        print('::error::Cannot evaluate runner resources. Use a finite RAM threshold between 2 and 128 GiB on a supported Linux runner.')
        return 1
    print(f'::notice::Runner resources: RAM={ram:.2f} GiB (required {minimum:.2f}), '
          f'free disk={disk:.2f} GiB (required 45.00).')
    report = {'ram_gib': ram, 'minimum_ram_gib': minimum, 'free_disk_gib': disk,
              'minimum_disk_gib': 45, 'errors': errors}
    Path('logs').mkdir(exist_ok=True)
    Path('logs/runner-resources.json').write_text(json.dumps(report, indent=2) + '\n')
    for error in errors:
        print('::error::' + error)
    return 1 if errors else 0


if __name__ == '__main__':
    raise SystemExit(main())
