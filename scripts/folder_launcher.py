"""Open local folders in a separate process, without Qt platform URL handlers."""
from pathlib import Path
import shutil


def directory_command(value):
    folder = Path(value).expanduser().resolve(strict=True)
    if not folder.is_dir():
        raise ValueError('目录已不存在或无法访问，请重新分析。')
    for program in ('peony', 'xdg-open'):
        executable = shutil.which(program)
        if executable:
            return executable, [str(folder)]
    raise RuntimeError('未找到文件管理器 peony 或 xdg-open。')


def launch_directory(parent, value):
    from PyQt5.QtCore import QProcess, QProcessEnvironment
    from PyQt5.QtWidgets import QMessageBox
    try:
        executable, arguments = directory_command(value)
    except Exception as exc:
        QMessageBox.warning(parent, '打开文件夹失败', str(exc))
        return False
    process = QProcess(parent)
    environment = QProcessEnvironment.systemEnvironment()
    # The child should load its own desktop plugins rather than our Qt settings.
    for name in ('QT_QPA_PLATFORM', 'QT_PLUGIN_PATH', 'QT_QPA_PLATFORM_PLUGIN_PATH', 'QML2_IMPORT_PATH'):
        environment.remove(name)
    process.setProcessEnvironment(environment)
    process.setProcessChannelMode(QProcess.MergedChannels)
    handled = {'done': False}
    def failed(message):
        if not handled['done']:
            handled['done'] = True
            QMessageBox.warning(parent, '打开文件夹失败', '{}\n\n目录：{}'.format(message, value))
    def error(code):
        failed(process.errorString())
        if code == QProcess.FailedToStart:
            process.deleteLater()
    def finished(code, status):
        if code or status == QProcess.CrashExit:
            failed('文件管理器未正常完成打开请求。\n' + bytes(process.readAllStandardOutput()).decode('utf-8', errors='replace')[:1000])
        process.deleteLater()
    process.errorOccurred.connect(error)
    process.finished.connect(finished)
    process.start(executable, arguments)
    return True
