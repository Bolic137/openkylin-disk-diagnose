#!/usr/bin/env python3
"""Install the packaged skill into a selected, documented Agent directory."""
import argparse
from pathlib import Path
import shutil
import tempfile


def main():
    parser = argparse.ArgumentParser(description='为当前用户的Agent安装磁盘诊断Skill')
    parser.add_argument('--agent', choices=['openclaw', 'kylin-bot', 'workbuddy'], required=True)
    args = parser.parse_args()
    home = Path.home()
    roots = {
        'openclaw': home / '.openclaw/skills/linux-generic',
        'kylin-bot': home / '.kylinbot/workspace/skills',
        'workbuddy': home / '.workbuddy/skills',
    }
    destination = roots[args.agent] / 'linux-disk-diagnose'
    if destination.exists() or destination.is_symlink():
        parser.exit(1, '目标已存在，请先检查并备份原技能：{}\n'.format(destination))
    source = Path(__file__).resolve().parents[1]
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.disk-skill-', dir=str(destination.parent)) as temporary:
        staging = Path(temporary) / 'linux-disk-diagnose'
        (staging / 'scripts').mkdir(parents=True)
        for name in ['SKILL.md', 'README.md', 'LICENSE']:
            shutil.copy2(source / name, staging / name)
        shutil.copy2(source / 'scripts/disk_diagnose.py', staging / 'scripts/disk_diagnose.py')
        (staging / 'tests').mkdir()
        shutil.copy2(source / 'tests/test_disk_diagnose.py', staging / 'tests/test_disk_diagnose.py')
        staging.rename(destination)
    print('已安装到 {}。请按宿主要求重新加载技能，并验证一次自然语言调用。'.format(destination))


if __name__ == '__main__':
    main()
