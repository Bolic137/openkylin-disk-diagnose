#!/usr/bin/env python3
"""Generate small, clearly labelled demonstration data in a new directory."""
import argparse
import os
import time
from pathlib import Path


def create_demo(path, cleanup=False):
    """Create a new directory only; existing files are never overwritten."""
    root = Path(path).expanduser().absolute()
    root.mkdir(parents=True, exist_ok=False)
    samples = [('videos/demo-video.mp4', 12), ('archives/demo-archive.zip', 8),
               ('documents/demo-document.pdf', 6), ('logs/demo-log.txt', 4)]
    if cleanup:
        samples += [('installers/old-installer.deb', 6), ('installers/old-system.iso', 10),
                    ('installers/recent-installer.rpm', 2), ('installers/portable.AppImage', 1)]
    block = b'Generated demonstration data. ' * 2048
    for name, mib in samples:
        destination = root / name
        destination.parent.mkdir(exist_ok=True)
        remaining = mib * 1048576
        with destination.open('xb') as output:
            while remaining:
                chunk = block[:min(len(block), remaining)]
                output.write(chunk)
                remaining -= len(chunk)
        if cleanup and destination.name in ('old-installer.deb', 'old-system.iso', 'portable.AppImage'):
            old = time.time() - 45 * 86400
            os.utime(destination, (old, old))
    (root / 'README.txt').write_text('这些全部是自动生成的磁盘诊断演示数据。扩展名和模拟旧时间戳仅用于展示；文件不是有效的视频、文档、安装包或应用程序。\n', encoding='utf-8')
    return root


def main():
    parser = argparse.ArgumentParser(description='生成磁盘诊断演示数据，拒绝覆盖既有目录')
    parser.add_argument('path')
    parser.add_argument('--cleanup', action='store_true', help='追加旧安装包、近期安装包和AppImage模拟样本，便于录屏')
    args = parser.parse_args()
    try:
        root = create_demo(args.path, args.cleanup)
    except FileExistsError:
        parser.exit(2, '目标已存在，请选择一个新的演示目录。\n')
    print(root)
    print('已生成{}MiB样本及说明文件；所有内容和旧时间戳均为演示用途。'.format(49 if args.cleanup else 30))


if __name__ == '__main__':
    main()
