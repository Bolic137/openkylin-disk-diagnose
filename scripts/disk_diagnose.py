#!/usr/bin/env python3
"""Read-only directory diagnostics. Python 3.8+, standard library only."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import heapq
import json
import math
import os
from pathlib import Path
import stat
import sys
import time


class DiagnosisError(ValueError):
    def __init__(self, code, message):
        self.code = code
        super().__init__(message)


def positive_integer(value, name, minimum, maximum):
    if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
        raise DiagnosisError('INVALID_ARGUMENT', '{} must be {}..{}'.format(name, minimum, maximum))


def scan(path, top_n=10, min_size=0, metric='auto', allowed_root=None,
         timeout=30, max_entries=1000000, max_depth=128, cancel=None, progress=None, map_limit=0):
    """Return a JSON-serializable report; do not read file contents or modify files.

    On POSIX, traversal opens directories relative to verified directory handles
    with O_NOFOLLOW. Windows uses checked paths and skips reparse points.
    Directory ranking covers immediate child directories, including descendants.
    """
    positive_integer(top_n, 'top_n', 1, 100)
    positive_integer(min_size, 'min_size', 0, 2**63 - 1)
    positive_integer(max_entries, 'max_entries', 1, 10000000)
    positive_integer(max_depth, 'max_depth', 1, 256)
    positive_integer(map_limit, 'map_limit', 0, 50000)
    if isinstance(timeout, bool) or not isinstance(timeout, (float, int)) or not math.isfinite(timeout) or not 0 < timeout <= 3600:
        raise DiagnosisError('INVALID_ARGUMENT', 'timeout must be finite and in (0, 3600]')
    if metric not in ('auto', 'allocated', 'apparent'):
        raise DiagnosisError('INVALID_ARGUMENT', 'metric must be auto, allocated or apparent')
    if not isinstance(path, (str, os.PathLike)) or not str(path).strip() or '\x00' in str(path):
        raise DiagnosisError('INVALID_PATH', 'A nonempty directory path is required')
    if allowed_root is not None and (not isinstance(allowed_root, (str, os.PathLike)) or not str(allowed_root).strip() or '\x00' in str(allowed_root)):
        raise DiagnosisError('INVALID_PATH', 'allowed_root must be a nonempty directory path')
    original_path = Path(path).expanduser()
    try:
        first_stat = original_path.lstat()
        if stat.S_ISLNK(first_stat.st_mode) or getattr(first_stat, 'st_file_attributes', 0) & 0x400:
            raise DiagnosisError('SYMLINK_ROOT', 'Choose the real directory explicitly, not a symbolic link or junction')
        root = original_path.resolve(strict=True)
        if allowed_root is not None:
            boundary = Path(allowed_root).expanduser().resolve(strict=True)
            try:
                root.relative_to(boundary)
            except ValueError:
                raise DiagnosisError('OUTSIDE_ALLOWED_ROOT', 'Directory is outside the authorized root')
        if not stat.S_ISDIR(first_stat.st_mode):
            raise DiagnosisError('NOT_DIRECTORY', 'Path must identify a directory')
    except OSError as exc:
        raise DiagnosisError('PATH_ERROR', str(exc)) from exc

    started = time.monotonic()
    secure_handles = os.name == 'posix' and hasattr(os, 'O_NOFOLLOW')
    flags = os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0) | getattr(os, 'O_NOFOLLOW', 0)
    root_fd = None
    try:
        if secure_handles:
            root_fd = os.open(str(root), flags)
            root_stat = os.fstat(root_fd)
        else:
            root_stat = root.stat()
        if (first_stat.st_dev, first_stat.st_ino) != (root_stat.st_dev, root_stat.st_ino):
            raise DiagnosisError('ROOT_CHANGED', 'Directory changed during validation; retry')
        effective_metric = ('allocated' if hasattr(root_stat, 'st_blocks') else 'apparent') if metric == 'auto' else metric
        if effective_metric == 'allocated' and not hasattr(root_stat, 'st_blocks'):
            raise DiagnosisError('UNSUPPORTED_METRIC', 'Allocated-block accounting is unavailable on this system')
        iterator = os.scandir(root_fd if secure_handles else root)
    except (OSError, DiagnosisError) as exc:
        if root_fd is not None:
            os.close(root_fd)
        if isinstance(exc, DiagnosisError):
            raise
        raise DiagnosisError('ROOT_UNREADABLE', str(exc)) from exc

    errors = []
    reasons = Counter()
    partial = False
    entries_seen = files_seen = directories_seen = hardlinks_deduplicated = 0
    total = apparent_total = 0
    seen_files = set()
    top_files = []
    categories = {}
    directory_totals = {}
    # Frames are directory path, open descriptor, iterator, first child, depth.
    map_root = {'path': str(root), 'kind': 'directory', 'bytes': 0, 'children': []} if map_limit else None
    map_count = 1 if map_root else 0
    map_limited = False
    frames = [(root, root_fd, iterator, None, 0, map_root)]

    def skip(item, code, message, incomplete=False):
        nonlocal partial
        reasons[code] += 1
        partial = partial or incomplete
        if len(errors) < 100:
            errors.append({'path': str(item), 'code': code, 'message': message})

    try:
        while frames:
            current, descriptor, entries, first_child, depth, map_parent = frames[-1]
            if cancel is not None and cancel():
                skip(current, 'CANCELLED', 'Cancelled by user; partial results retained', True)
                break
            if progress is not None and entries_seen % 128 == 0:
                progress({'entries': entries_seen, 'files': files_seen, 'bytes': total})
            if time.monotonic() - started >= timeout:
                skip(current, 'TIME_LIMIT', 'Scan stopped at the time budget', True)
                break
            try:
                entry = next(entries)
            except StopIteration:
                entries.close()
                if descriptor is not None:
                    os.close(descriptor)
                frames.pop()
                continue
            except OSError as exc:
                skip(current, 'DIRECTORY_READ_ERROR', str(exc), True)
                entries.close()
                if descriptor is not None:
                    os.close(descriptor)
                frames.pop()
                continue
            if entries_seen >= max_entries:
                skip(current, 'ENTRY_LIMIT', 'Scan stopped at the entry budget', True)
                break
            entries_seen += 1
            item = current / entry.name
            try:
                info = entry.stat(follow_symlinks=False)
                # Windows DirEntry.stat may omit device/inode fields; lstat
                # provides the volume identity required for hard-link counting.
                if os.name == 'nt':
                    info = item.lstat()
                if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
                    skip(item, 'LINK_SKIPPED', 'Symbolic link or reparse point skipped')
                    continue
                if info.st_dev != root_stat.st_dev:
                    skip(item, 'OTHER_FILESYSTEM', 'Different filesystem skipped', True)
                    continue
                if stat.S_ISDIR(info.st_mode):
                    directories_seen += 1
                    child = first_child or entry.name
                    directory_totals.setdefault(child, 0)
                    if depth >= max_depth:
                        skip(item, 'DEPTH_LIMIT', 'Directory depth budget reached', True)
                        continue
                    child_fd = None
                    try:
                        if secure_handles:
                            child_fd = os.open(entry.name, flags, dir_fd=descriptor)
                            opened = os.fstat(child_fd)
                        else:
                            opened = item.lstat()
                        if (opened.st_dev, opened.st_ino) != (info.st_dev, info.st_ino) or not stat.S_ISDIR(opened.st_mode):
                            raise OSError('Directory identity changed during scan')
                        child_entries = os.scandir(child_fd if secure_handles else item)
                    except OSError:
                        if child_fd is not None:
                            os.close(child_fd)
                        raise
                    map_child = None
                    if map_parent is not None and map_count < map_limit:
                        map_child = {'path': str(item), 'kind': 'directory', 'bytes': 0, 'children': []}
                        map_parent['children'].append(map_child)
                        map_count += 1
                    elif map_limit:
                        map_limited = True
                    frames.append((item, child_fd, child_entries, child, depth + 1, map_child))
                    continue
                if not stat.S_ISREG(info.st_mode):
                    skip(item, 'SPECIAL_FILE', 'Non-regular file skipped')
                    continue
                identity = (info.st_dev, info.st_ino)
                if info.st_ino and identity in seen_files:
                    hardlinks_deduplicated += 1
                    continue
                if info.st_ino:
                    seen_files.add(identity)
                size = info.st_blocks * 512 if effective_metric == 'allocated' else info.st_size
                total += size
                apparent_total += info.st_size
                files_seen += 1
                if map_limit:
                    for frame in frames:
                        if frame[5] is not None:
                            frame[5]['bytes'] += size
                    if map_parent is not None and map_count < map_limit:
                        map_parent['children'].append({'path': str(item), 'kind': 'file', 'bytes': size})
                        map_count += 1
                    else:
                        map_limited = True
                suffix = item.suffix.lower() or '(无扩展名)'
                category = categories.setdefault(suffix, {'bytes': 0, 'files': 0})
                category['bytes'] += size
                category['files'] += 1
                if first_child:
                    directory_totals[first_child] += size
                if size >= min_size:
                    candidate = (size, str(item))
                    if len(top_files) < top_n:
                        heapq.heappush(top_files, candidate)
                    elif candidate > top_files[0]:
                        heapq.heapreplace(top_files, candidate)
            except OSError as exc:
                skip(item, 'ENTRY_ERROR', str(exc), True)
    finally:
        for _, descriptor, entries, _, _, _ in reversed(frames):
            entries.close()
            if descriptor is not None:
                os.close(descriptor)

    type_rows = [{'extension': name, **value, 'percent': round(value['bytes'] / total * 100, 2) if total else 0.0} for name, value in categories.items()]
    type_rows.sort(key=lambda row: (-row['bytes'], row['extension']))
    directories = [{'path': str(root / name), 'bytes': size} for name, size in directory_totals.items() if size >= min_size]
    directories.sort(key=lambda row: (-row['bytes'], row['path']))
    report = {
        'schema_version': '1.0', 'status': 'partial' if partial else 'ok',
        'root': str(root), 'generated_at': datetime.now(timezone.utc).isoformat(),
        'metric': effective_metric, 'total_bytes': total, 'apparent_bytes': apparent_total,
        'files': files_seen, 'directories': directories_seen, 'entries_seen': entries_seen,
        'hardlinks_deduplicated': hardlinks_deduplicated,
        'elapsed_seconds': round(time.monotonic() - started, 4),
        'top_files': [{'path': name, 'bytes': size} for size, name in sorted(top_files, reverse=True)],
        'top_directories': directories[:top_n], 'types': type_rows,
        'skipped_counts': dict(reasons), 'skipped_details': errors,
        'skipped_details_truncated': sum(reasons.values()) > len(errors),
        'parameters': {'top_n': top_n, 'min_size': min_size, 'timeout': timeout, 'max_entries': max_entries, 'max_depth': max_depth},
        'accounting': 'Regular files only; hard links counted once at first encountered path. Immediate directories include descendants. Symlinks and other filesystems skipped. Shared/compressed blocks may differ from reclaimable space. Live traversal is not a filesystem snapshot.',
    }
    if map_root is not None:
        report['space_map'] = {'root': map_root, 'limited': map_limited, 'node_limit': map_limit, 'nodes': map_count}
    return report


def human_size(value):
    number = float(value)
    for unit in ('B', 'KiB', 'MiB', 'GiB', 'TiB', 'PiB'):
        if number < 1024 or unit == 'PiB':
            return '{:.2f} {}'.format(number, unit)
        number /= 1024


def text_report(report):
    # JSON quoting makes newlines and control characters in filenames visible.
    quote = lambda value: json.dumps(value, ensure_ascii=False)
    lines = ['磁盘空间诊断报告', '目录 ' + quote(report['root']),
             '状态 ' + ('部分完成' if report['status'] == 'partial' else '完成'),
             '统计口径 ' + ('已分配块' if report['metric'] == 'allocated' else '逻辑文件大小'),
             '文件占用合计 ' + human_size(report['total_bytes']),
             '唯一文件 {}，子目录 {}，硬链接去重 {}'.format(report['files'], report['directories'], report['hardlinks_deduplicated']), '', '大文件排行']
    for item in report['top_files']:
        lines.append('{}  {}'.format(human_size(item['bytes']), quote(item['path'])))
    lines.extend(['', '一级子目录排行'])
    for item in report['top_directories']:
        lines.append('{}  {}'.format(human_size(item['bytes']), quote(item['path'])))
    lines.extend(['', '按扩展名汇总'])
    for item in report['types']:
        lines.append('{}  {}  {:.2f}%  {}个'.format(quote(item['extension']), human_size(item['bytes']), item['percent'], item['files']))
    lines.extend(['', '跳过项 ' + json.dumps(report['skipped_counts'], ensure_ascii=False)])
    for item in report['skipped_details']:
        lines.append('{}  {}  {}'.format(item['code'], quote(item['path']), quote(item['message'])))
    lines.extend(['', '建议优先人工核对排行中的大文件，确认用途及备份情况。',
                  '统计仅覆盖常规文件，硬链接归入首次遍历到的路径。目录自身元数据、共享块和压缩可能使实际可回收空间不同。'])
    return '\n'.join(lines)


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise DiagnosisError('INVALID_ARGUMENT', message)


def main(argv=None):
    parser = Parser(description='Read-only disk diagnostics for an authorized directory')
    parser.add_argument('path', help='Directory authorized by the user')
    parser.add_argument('--top-n', type=int, default=10)
    parser.add_argument('--min-size', type=int, default=0, help='Bytes; filters rankings only')
    parser.add_argument('--metric', choices=['auto', 'allocated', 'apparent'], default='auto')
    parser.add_argument('--allowed-root', help='Optional narrower Agent policy boundary')
    parser.add_argument('--timeout', type=float, default=30)
    parser.add_argument('--max-entries', type=int, default=1000000)
    parser.add_argument('--max-depth', type=int, default=128)
    parser.add_argument('--format', choices=['json', 'text'], default='json')
    try:
        args = parser.parse_args(argv)
        report = scan(args.path, args.top_n, args.min_size, args.metric, args.allowed_root,
                      args.timeout, args.max_entries, args.max_depth)
        print(text_report(report) if args.format == 'text' else json.dumps(report, ensure_ascii=False, indent=2))
        return 3 if report['status'] == 'partial' else 0
    except DiagnosisError as exc:
        print(json.dumps({'schema_version': '1.0', 'status': 'error', 'error': {'code': exc.code, 'message': str(exc)}}, ensure_ascii=False))
        return 2
    except KeyboardInterrupt:
        print(json.dumps({'status': 'error', 'error': {'code': 'INTERRUPTED', 'message': 'Scan cancelled'}}))
        return 130


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='backslashreplace')
    sys.exit(main())
