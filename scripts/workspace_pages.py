"""Capacity dashboard and explicit-confirmation cleanup pages for the Qt app."""
from pathlib import Path
from datetime import datetime
import shutil
import uuid
import os
from PyQt5.QtCore import QThread, Qt, pyqtSignal, QStandardPaths, QUrl
from PyQt5.QtGui import QDesktopServices, QIntValidator
from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLineEdit,
    QComboBox, QTreeWidget, QTreeWidgetItem, QMessageBox, QFileDialog, QProgressBar, QDialog, QDialogButtonBox)
from cleanup import CleanupStore, candidates
from desktop_design import card, label
from disk_diagnose import human_size
from capacity_visual import CapacityDial
from make_demo import create_demo
from cleanup_batch import run_batch


def open_system_trash(parent):
    if os.name != 'posix' or not QDesktopServices.openUrl(QUrl('trash:///')):
        QMessageBox.information(parent, '回收站', '请在Linux文件管理器中打开回收站，当前桌面未能打开该入口。')


class Task(QThread):
    done = pyqtSignal(object)
    failed = pyqtSignal(str)
    def __init__(self, function, parent):
        super().__init__(parent)
        self.function = function
    def run(self):
        try:
            self.done.emit(self.function(self))
        except Exception as exc:
            self.failed.emit(str(exc))


class PresetNumber(QComboBox):
    """Editable numeric presets, without spin buttons or wheel changes."""
    def __init__(self, choices, maximum, default, parent=None):
        super().__init__(parent)
        self.maximum = maximum
        self.previous = default
        self.setEditable(True)
        self.setInsertPolicy(QComboBox.NoInsert)
        self.addItems([str(number) for number in choices])
        self.lineEdit().setValidator(QIntValidator(0, maximum, self))
        self.lineEdit().editingFinished.connect(lambda: self.setValue(self.value()))
        self.setMinimumWidth(100)
        self.setValue(default)

    def value(self):
        text = self.currentText().strip()
        if text.isdecimal() and 0 <= int(text) <= self.maximum:
            self.previous = int(text)
        return self.previous

    def setValue(self, number):
        self.previous = max(0, min(self.maximum, int(number)))
        self.setCurrentText(str(self.previous))

    def wheelEvent(self, event):
        event.ignore()


class TrashConfirm(QDialog):
    def __init__(self, rows, parent=None):
        super().__init__(parent)
        self.setWindowTitle('确认移入回收站')
        self.resize(650, 330)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(22, 20, 22, 20)
        outer.addWidget(label('确认移入回收站', 'section'))
        summary = label('已选择 {} 个文件，共 {}。移入回收站后通常仍占磁盘空间。'.format(len(rows), human_size(sum(row['bytes'] for row in rows))))
        summary.setWordWrap(True)
        outer.addWidget(summary)
        self.files = QTreeWidget()
        self.files.setHeaderLabels(['文件完整路径', '大小'])
        self.files.setRootIsDecorated(False)
        self.files.setColumnWidth(0, 450)
        for row in rows:
            item = QTreeWidgetItem([row['path'], human_size(row['bytes'])])
            item.setToolTip(0, row['path'])
            self.files.addTopLevelItem(item)
        outer.addWidget(self.files, 1)
        buttons = QDialogButtonBox()
        self.cancel = buttons.addButton('取消', QDialogButtonBox.RejectRole)
        self.confirm = buttons.addButton('确认移入回收站', QDialogButtonBox.AcceptRole)
        self.confirm.setObjectName('primary')
        self.confirm.setAutoDefault(False)
        self.cancel.setDefault(True)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        outer.addWidget(buttons)


class CapacityPage(QWidget):
    demo_ready = pyqtSignal(str)

    def __init__(self, open_analysis, open_cleanup):
        super().__init__()
        self.worker = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(42, 32, 42, 28)
        layout.setSpacing(18)
        header = QHBoxLayout()
        header.addStretch()
        self.demo_button = QPushButton('生成演示数据')
        self.demo_button.clicked.connect(self.prepare_demo)
        header.addWidget(self.demo_button, 0, Qt.AlignTop)
        refresh = QPushButton('刷新容量')
        refresh.clicked.connect(self.refresh)
        header.addWidget(refresh, 0, Qt.AlignTop)
        layout.addLayout(header)
        hero = QHBoxLayout()
        self.dial = CapacityDial()
        hero.addWidget(self.dial, 4)
        body = QVBoxLayout()
        body.setSpacing(10)
        body.addStretch()
        body.addWidget(label('主文件夹所在磁盘', 'muted'))
        self.capacity = label('', 'hero')
        body.addWidget(self.capacity)
        body.addWidget(label('可用空间', 'muted'))
        self.detail = label('', 'muted')
        self.detail.setWordWrap(True)
        body.addWidget(self.detail)
        primary = QPushButton('开始空间分析  →')
        primary.setObjectName('primary')
        primary.clicked.connect(lambda: open_analysis(str(Path.home())))
        body.addWidget(primary, 0, Qt.AlignLeft)
        body.addStretch()
        hero.addLayout(body, 5)
        layout.addLayout(hero, 1)
        row = QHBoxLayout()
        row.setSpacing(24)
        for title, path in [('分析下载目录', Path(QStandardPaths.writableLocation(QStandardPaths.DownloadLocation))), ('分析主文件夹', Path.home())]:
            button = QPushButton(title + '  ↗')
            button.clicked.connect(lambda _, p=path: open_analysis(str(p if p.exists() else Path.home())))
            row.addWidget(button)
        cleanup = QPushButton('核对旧安装包  ↗')
        cleanup.clicked.connect(open_cleanup)
        row.addWidget(cleanup)
        layout.addLayout(row)
        self.refresh()

    def prepare_demo(self):
        if self.worker:
            return
        parent = QFileDialog.getExistingDirectory(self, '选择保存演示目录的位置（约49MiB）', str(Path.home()))
        if not parent:
            return
        try:
            relative = Path(parent).resolve().relative_to(Path.home().resolve())
            if any(part.startswith('.') for part in relative.parts):
                raise ValueError('hidden folder')
        except ValueError:
            QMessageBox.information(self, '选择演示位置', '请在主文件夹内选择非隐藏目录，便于同时演示清理和恢复。')
            return
        target = Path(parent) / ('disk-demo-' + datetime.now().strftime('%Y%m%d-%H%M%S') + '-' + uuid.uuid4().hex[:4])
        self.demo_button.setEnabled(False)
        self.demo_button.setText('正在生成…')
        self.worker = Task(lambda _: str(create_demo(target, cleanup=True)), self)
        self.worker.done.connect(self.demo_ready.emit)
        self.worker.failed.connect(lambda text: QMessageBox.warning(self, '样本生成未完成', '{}\n测试目录：{}'.format(text, target)))
        self.worker.finished.connect(self.finish_demo)
        self.worker.start()

    def finish_demo(self):
        self.worker.deleteLater()
        self.worker = None
        self.demo_button.setEnabled(True)
        self.demo_button.setText('生成演示数据')
    def refresh(self):
        try:
            usage = shutil.disk_usage(Path.home())
            self.capacity.setText(human_size(usage.free))
            self.dial.set_usage(usage.used, usage.total)
            self.detail.setText('总容量 {}     已用 {}\n{}'.format(human_size(usage.total), human_size(usage.used), Path.home()))
        except OSError as exc:
            self.detail.setText(str(exc))


class CleanupPage(QWidget):
    records_requested = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.worker = None
        self.preview = None
        self.last_result = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(14)
        layout.addWidget(label('清理候选', 'title'))
        note = label('旧安装包只作为候选；请核对用途后勾选。文件会移入系统回收站，不会在这里永久删除。', 'muted')
        note.setWordWrap(True)
        layout.addWidget(note)
        controls = QHBoxLayout()
        self.path = QLineEdit(QStandardPaths.writableLocation(QStandardPaths.DownloadLocation))
        controls.addWidget(self.path, 1)
        choose = QPushButton('选择目录')
        choose.clicked.connect(self.choose)
        controls.addWidget(choose)
        layout.addLayout(controls)
        options = QHBoxLayout()
        options.addWidget(label('至少未修改'))
        self.days = PresetNumber([0, 7, 15, 30, 60, 90, 180, 365], 36500, 30)
        self.days.setAccessibleName('至少未修改天数')
        self.days.setToolTip('选择常用天数，也可直接输入0至36500的整数')
        options.addWidget(self.days)
        options.addWidget(label('天'))
        options.addWidget(label('最小大小'))
        self.minimum = PresetNumber([0, 10, 50, 100, 500, 1024], 1000000, 0)
        self.minimum.setAccessibleName('最小文件大小MiB')
        self.minimum.setToolTip('选择常用大小，也可直接输入0至1000000的整数；0表示不限大小')
        options.addWidget(self.minimum)
        options.addWidget(label('MiB'))
        options.addStretch()
        self.scan_button = QPushButton('查找候选')
        self.scan_button.setObjectName('primary')
        self.scan_button.clicked.connect(self.scan)
        options.addWidget(self.scan_button)
        self.cancel_button = QPushButton('取消')
        self.cancel_button.clicked.connect(lambda: self.worker.requestInterruption() if self.worker else None)
        options.addWidget(self.cancel_button)
        layout.addLayout(options)
        self.summary = label('范围：主文件夹内非隐藏子目录；类型：.deb / .rpm / .iso。', 'muted')
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)
        self.table = QTreeWidget()
        self.table.setHeaderLabels(['勾选 / 文件名', '逻辑大小', '候选原因', '完整路径'])
        self.table.setRootIsDecorated(False)
        self.table.setColumnWidth(0, 280)
        self.table.setColumnWidth(1, 110)
        self.table.setColumnWidth(2, 300)
        self.table.itemChanged.connect(self.selection_changed)
        layout.addWidget(self.table, 1)
        self.selection = label('尚未勾选文件', 'section')
        layout.addWidget(self.selection)
        self.trash_button = QPushButton('将勾选文件移入回收站')
        self.trash_button.setEnabled(False)
        self.trash_button.clicked.connect(self.trash_selected)
        layout.addWidget(self.trash_button)
        self.outcome = label('', 'section')
        self.outcome.setWordWrap(True)
        layout.addWidget(self.outcome)
        self.result_actions = QWidget()
        actions = QHBoxLayout(self.result_actions)
        actions.setContentsMargins(0, 0, 0, 0)
        records = QPushButton('查看操作记录')
        records.clicked.connect(lambda: self.records_requested.emit())
        actions.addWidget(records)
        trash = QPushButton('打开系统回收站')
        trash.clicked.connect(lambda: open_system_trash(self))
        actions.addWidget(trash)
        self.failure_button = QPushButton('查看失败原因')
        self.failure_button.clicked.connect(self.show_failures)
        actions.addWidget(self.failure_button)
        actions.addStretch()
        self.result_actions.hide()
        layout.addWidget(self.result_actions)

    def show_failures(self):
        if not self.last_result or not self.last_result['details']:
            return
        dialog = QMessageBox(self)
        dialog.setWindowTitle('未完成项目')
        dialog.setTextFormat(Qt.PlainText)
        dialog.setText('以下文件未能确认移入回收站，请核对原因后重新扫描。')
        dialog.setDetailedText('\n'.join(self.last_result['details']))
        dialog.exec_()
    def choose(self):
        path = QFileDialog.getExistingDirectory(self, '选择清理候选目录', self.path.text())
        if path:
            self.path.setText(path)
    def launch(self, function, callback):
        if self.worker:
            return
        self.scan_button.setEnabled(False)
        self.trash_button.setEnabled(False)
        self.worker = Task(function, self)
        self.worker.done.connect(callback)
        self.worker.failed.connect(lambda text: QMessageBox.warning(self, '操作未完成', text))
        self.worker.finished.connect(self.finish)
        self.worker.start()
    def finish(self):
        self.worker.deleteLater()
        self.worker = None
        self.scan_button.setEnabled(True)
        self.selection_changed()
    def scan(self):
        if self.worker:
            return
        root, days, minimum = self.path.text(), self.days.value(), self.minimum.value() * 1048576
        self.summary.setText('正在查找候选…')
        self.preview = None
        self.table.clear()
        self.outcome.setText('')
        self.result_actions.hide()
        self.last_result = None
        self.launch(lambda task: candidates(root, days, minimum, task.isInterruptionRequested), self.show_preview)
    def show_preview(self, preview):
        self.preview = preview
        self.table.clear()
        for candidate in preview['rows']:
            item = QTreeWidgetItem([Path(candidate['path']).name, human_size(candidate['bytes']), candidate['reason'], candidate['path']])
            item.setData(0, Qt.UserRole, candidate)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(0, Qt.Unchecked)
            self.table.addTopLevelItem(item)
        self.summary.setText('{} · {} 个候选 · 仅表示可供人工核对，不等于垃圾。{}'.format('部分扫描（已取消或达到限额）' if preview['partial'] else '扫描完成', len(preview['rows']), '；'.join(preview['errors'][:2])))
        self.selection_changed()
    def selected(self):
        return [self.table.topLevelItem(i).data(0, Qt.UserRole) for i in range(self.table.topLevelItemCount()) if self.table.topLevelItem(i).checkState(0) == Qt.Checked]
    def selection_changed(self, *_):
        rows = self.selected()
        self.table.blockSignals(True)
        for index in range(self.table.topLevelItemCount()):
            item = self.table.topLevelItem(index)
            candidate = item.data(0, Qt.UserRole)
            if candidate:
                item.setText(0, '{} · {}'.format('已选择' if item.checkState(0) == Qt.Checked else '未选择', Path(candidate['path']).name))
        self.table.blockSignals(False)
        self.selection.setText('已勾选 {} 个，共 {}；移入回收站不代表立即释放空间。'.format(len(rows), human_size(sum(row['bytes'] for row in rows))))
        self.trash_button.setText('将已选 {} 个文件移入回收站'.format(len(rows)) if rows else '请先勾选要移入回收站的文件')
        self.trash_button.setEnabled(bool(rows) and self.preview is not None and self.worker is None)
    def trash_selected(self):
        if self.worker:
            return
        rows, preview = self.selected(), self.preview
        if not rows or not preview:
            return
        dialog = TrashConfirm(rows, self)
        if dialog.exec_() != QDialog.Accepted:
            return
        def move(task):
            return run_batch(rows, preview, CleanupStore(), task.isInterruptionRequested)
        def done(result):
            self.last_result = result
            self.preview = None
            self.table.clear()
            self.summary.setText('操作结果已记录；移入回收站通常仍占磁盘空间。')
            self.outcome.setText('已移入 {} 项 · 失败/待核对 {} 项 · 未处理 {} 项\n移入文件合计 {}（不是已释放容量）'.format(result['succeeded'], result['failed'], result['cancelled'], human_size(result['moved_bytes'])))
            self.failure_button.setEnabled(bool(result['details']))
            self.result_actions.show()
        self.launch(move, done)


class RecordsPage(QWidget):
    def __init__(self):
        super().__init__()
        self.worker = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.addWidget(label('操作记录', 'title'))
        self.note = label('只记录本软件的回收站操作。恢复不会覆盖原位置的同名文件。', 'muted')
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        refresh = QPushButton('刷新记录')
        refresh.clicked.connect(self.refresh)
        layout.addWidget(refresh)
        self.clear_button = QPushButton('清空全部记录')
        self.clear_button.clicked.connect(self.clear_records)
        layout.addWidget(self.clear_button)
        trash = QPushButton('打开系统回收站')
        trash.clicked.connect(lambda: open_system_trash(self))
        layout.addWidget(trash)
        self.table = QTreeWidget()
        self.table.setHeaderLabels(['文件', '大小', '状态', '时间', '说明'])
        self.table.setRootIsDecorated(False)
        self.table.setColumnWidth(0, 320)
        layout.addWidget(self.table, 1)
        self.restore_button = QPushButton('恢复所选记录到原位置')
        self.restore_button.clicked.connect(self.restore)
        layout.addWidget(self.restore_button)
    def refresh(self):
        if self.worker:
            return
        self.table.clear()
        try:
            for row in CleanupStore().records():
                state = {'pending': '待核对', 'trashed': '已移入回收站', 'system-trash': '在系统回收站恢复', 'failed': '未完成', 'restored': '已恢复'}.get(row['state'], row['state'])
                item = QTreeWidgetItem([row['path'], human_size(row['size']), state, datetime.fromtimestamp(row['created']).strftime('%m-%d %H:%M'), row['message']])
                item.setData(0, Qt.UserRole, row)
                self.table.addTopLevelItem(item)
        except Exception as exc:
            self.note.setText(str(exc))
    def restore(self):
        item = self.table.currentItem()
        if not item or self.worker:
            return
        row = item.data(0, Qt.UserRole)
        if row['state'] != 'trashed':
            QMessageBox.information(self, '恢复提示', '这条记录不可自动恢复，请在系统回收站核对。')
            return
        if QMessageBox.question(self, '确认恢复', '恢复所选文件？原位置有同名文件时会停止。', QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel) != QMessageBox.Yes:
            return
        self.restore_button.setEnabled(False)
        self.clear_button.setEnabled(False)
        self.worker = Task(lambda _: CleanupStore().restore(row['id']), self)
        self.worker.done.connect(lambda _: self.note.setText('已恢复到原位置：{}'.format(row['path'])))
        def failed(text):
            self.note.setText('恢复未完成：' + text)
            QMessageBox.warning(self, '恢复未完成', text)
        self.worker.failed.connect(failed)
        self.worker.finished.connect(self.finish)
        self.worker.start()
    def finish(self):
        self.worker.deleteLater()
        self.worker = None
        self.restore_button.setEnabled(True)
        self.clear_button.setEnabled(True)
        self.refresh()

    def clear_records(self):
        if self.worker:
            return
        cleanup_page = getattr(self.window(), 'cleanup_page', None)
        if cleanup_page is not None and cleanup_page.worker is not None:
            QMessageBox.information(self, '操作正在进行', '请等待清理操作完成后，再清空记录。')
            return
        if QMessageBox.question(self, '清空全部操作记录', '确定清空全部操作记录吗？\n\n仅清除本软件的历史记录，不删除文件，也不清空系统回收站。\n清空后无法通过这些记录恢复文件，请改用系统回收站。\n此操作不可撤销。', QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel) != QMessageBox.Yes:
            return
        self.clear_button.setEnabled(False)
        self.restore_button.setEnabled(False)
        self.worker = Task(lambda _: CleanupStore().clear_records(), self)
        self.worker.done.connect(lambda count: self.note.setText('已清空 {} 条操作记录，文件和系统回收站未改变。'.format(count)))
        def failed(text):
            self.note.setText('清空记录未完成：' + text)
            QMessageBox.warning(self, '清空记录未完成', text)
        self.worker.failed.connect(failed)
        self.worker.finished.connect(self.finish)
        self.worker.start()
