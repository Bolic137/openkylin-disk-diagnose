#!/usr/bin/env python3
"""Opt-in real Gio test, only one uniquely generated 4KiB sample is moved."""
import argparse
import json
import os
from pathlib import Path
import sys
import time
import uuid
from cleanup import CleanupStore, GioTrash, candidates

def main():
    parser = argparse.ArgumentParser(description='用新建的4KiB样本验证Linux系统回收站与恢复')
    parser.add_argument('--run', action='store_true', help='同意创建样本，将该样本移入回收站后恢复')
    args = parser.parse_args()
    if not args.run:
        parser.exit(2, '请阅读说明后加 --run；只操作新建样本。\n')
    backend = GioTrash()
    folder = Path.home() / ('disk-cleanup-check-' + uuid.uuid4().hex[:10])
    folder.mkdir()
    sample = folder / 'generated-test.deb'
    content = b'Generated trash and restore test.\n'.ljust(4096, b'x')
    sample.write_bytes(content)
    old = time.time() - 40 * 86400
    os.utime(sample, (old, old))
    store = CleanupStore(folder / 'verification.sqlite3', backend)
    record = store.trash(candidates(folder)['rows'][0], folder, 30)
    result = {'test_directory': str(folder), 'sample_moved': not sample.exists(), 'record': store.records()[0]}
    if result['record']['state'] == 'trashed':
        store.restore(record)
        result['restored_bytes_match'] = sample.read_bytes() == content
    else:
        result['restored_bytes_match'] = False
    (folder / 'verification.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result['sample_moved'] and result['restored_bytes_match'] else 1

if __name__ == '__main__':
    sys.exit(main())
