#!/usr/bin/env python3
"""Collect real target-system test evidence, including an optional Qt smoke test."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile


def main():
    parser = argparse.ArgumentParser(description='在openKylin目标环境记录项目测试结果')
    parser.add_argument('--output', default='target-verification.json')
    parser.add_argument('--gui', action='store_true')
    args = parser.parse_args()
    system_file = Path('/etc/os-release')
    system = system_file.read_text() if system_file.exists() else ''
    if 'openkylin' not in system.lower():
        parser.exit(2, '当前系统未识别为openKylin，不能生成openKylin验收结论。\n')
    root = Path(__file__).resolve().parents[1]
    test = subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', str(root / 'tests'), '-v'], capture_output=True, text=True)
    evidence = {
        'generated_at': datetime.now(timezone.utc).isoformat(),
        'os_release': system, 'kernel': platform.release(),
        'architecture': platform.machine(), 'python': sys.version,
        'tests_exit_code': test.returncode,
        'tests_stdout': test.stdout, 'tests_stderr': test.stderr,
        'installed_desktop_launcher': shutil.which('openkylin-disk-diagnose'),
        'installed_cli': shutil.which('openkylin-disk-scan'),
        'agent_cli_candidates': {name: shutil.which(name) for name in ['kylin-bot', 'kylinbot', 'openclaw']},
        'agent_natural_language_call_verified': False,
    }
    if args.gui:
        from PyQt5.QtCore import QTimer, QSettings
        from PyQt5.QtWidgets import QApplication
        from desktop_app import DiskWindow
        application = QApplication([])
        with tempfile.TemporaryDirectory(prefix='disk-diagnose-smoke-') as directory:
            QSettings.setDefaultFormat(QSettings.IniFormat)
            QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, directory)
            (Path(directory) / 'sample.txt').write_bytes(b'x' * 4096)
            window = DiskWindow()
            window.navigation.setCurrentRow(1)
            window.path.setText(directory)
            window.metric.setCurrentIndex(window.metric.findData('apparent'))
            window.show()

            def inspect():
                if window.worker is not None:
                    QTimer.singleShot(100, inspect)
                    return
                report = window.report
                evidence['qt_gui_smoke_passed'] = bool(report and report['total_bytes'] == 4096 and window.export.isEnabled() and window.files.topLevelItemCount() == 1)
                screenshot = Path(args.output).resolve().with_suffix('.png')
                screenshot.parent.mkdir(parents=True, exist_ok=True)
                evidence['qt_screenshot_saved'] = window.grab().save(str(screenshot))
                window.close()
                application.quit()

            def start():
                window.start_scan()
                QTimer.singleShot(300, inspect)

            QTimer.singleShot(200, start)
            application.exec_()
    output = Path(args.output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding='utf-8')
    print(output)
    if test.returncode or (args.gui and not evidence.get('qt_gui_smoke_passed')):
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
