#!/usr/bin/env python3
"""Native Qt disk dashboard, sharing the read-only scanner with the Agent skill."""
import json
from pathlib import Path
import subprocess
import sys

try:
    from PyQt5.QtCore import QEvent, QSettings, QThread, QTimer, Qt, QSize, pyqtSignal
    from PyQt5.QtGui import QIcon
    from PyQt5.QtWidgets import (QApplication, QComboBox, QDialog, QFileDialog, QFormLayout,
        QHBoxLayout, QHeaderView, QLineEdit, QMainWindow, QMessageBox, QProgressBar,
        QPushButton, QScrollArea, QSpinBox, QTabWidget, QTreeWidget, QTreeWidgetItem,
        QVBoxLayout, QWidget, QListWidget, QStackedWidget, QSplitter, QAction, QActionGroup, QStyle)
except ImportError:
    sys.exit('请先安装Qt依赖：sudo apt install python3-pyqt5')

from desktop_design import RankingChart, TypeChart, card, label, stylesheet
from disk_diagnose import DiagnosisError, human_size, scan
from html_report import render_html
from workspace_pages import CapacityPage, CleanupPage, RecordsPage
from directory_trail import DirectoryTrail
from space_map import SpaceMapPage
from folder_launcher import launch_directory

ROOT = Path(__file__).resolve().parents[1]


class ScanWorker(QThread):
    result_ready = pyqtSignal(dict)
    progress_ready = pyqtSignal(dict)
    failed = pyqtSignal(str)

    def __init__(self, parameters, parent=None):
        super().__init__(parent)
        self.parameters = parameters

    def run(self):
        try:
            self.result_ready.emit(scan(**self.parameters, cancel=self.isInterruptionRequested, progress=self.progress_ready.emit))
        except DiagnosisError as exc:
            self.failed.emit('{}\n{}'.format(exc.code, exc))
        except Exception as exc:
            self.failed.emit('扫描失败：{}'.format(exc))


class ReportRow(QTreeWidgetItem):
    def __lt__(self, other):
        column = self.treeWidget().sortColumn()
        value, second = self.data(column, Qt.UserRole + 1), other.data(column, Qt.UserRole + 1)
        return value < second if value is not None and second is not None else super().__lt__(other)


def table(headers):
    result = QTreeWidget()
    result.setColumnCount(len(headers))
    result.setHeaderLabels(headers)
    result.setRootIsDecorated(False)
    result.setAlternatingRowColors(True)
    result.setUniformRowHeights(True)
    result.setSelectionMode(QTreeWidget.SingleSelection)
    result.header().setSectionResizeMode(QHeaderView.ResizeToContents)
    result.header().setStretchLastSection(True)
    return result


class DiskWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.report = None
        self.worker = None
        self.settings = QSettings('CourseGroup26', 'DiskDiagnose')
        self.setWindowTitle('存储洞察 · openKylin 磁盘空间诊断')
        self.setWindowIcon(QIcon(str(ROOT / 'assets/icon/icon.svg')))
        self.resize(1120, 810)
        screen = QApplication.primaryScreen()
        if screen:
            bounds = screen.availableGeometry()
            self.resize(min(1120, bounds.width() - 32), min(810, bounds.height() - 48))
        canvas = QWidget()
        canvas.setObjectName('canvas')
        outer = QVBoxLayout(canvas)
        outer.setContentsMargins(26, 22, 26, 18)
        outer.setSpacing(16)
        header = QHBoxLayout()
        heading = QVBoxLayout()
        heading.setSpacing(4)
        heading.addWidget(label('文件分析', 'title'))
        header.addLayout(heading)
        header.addStretch()
        bot = QPushButton('接入 Kylin Bot')
        bot.clicked.connect(self.show_bot)
        bot.hide()
        self.theme = QComboBox()
        for title, value in [('跟随系统', 'system'), ('浅色', 'light'), ('深色', 'dark')]:
            self.theme.addItem(title, value)
        self.theme.setCurrentIndex(max(0, self.theme.findData(self.settings.value('theme', 'system', type=str))))
        self.theme.currentIndexChanged.connect(self.apply_theme)
        self.theme.hide()
        outer.addLayout(header)

        scan_card, scan_layout = card()
        scan_heading = QHBoxLayout()
        scan_heading.addWidget(label('分析目录', 'section'))
        scan_heading.addStretch()
        advanced_button = QPushButton('分析选项')
        advanced_button.setCheckable(True)
        scan_heading.addWidget(advanced_button)
        scan_layout.addLayout(scan_heading)
        controls = QHBoxLayout()
        suggested = Path.home() / 'Downloads'
        self.path = QLineEdit(self.settings.value('path', str(suggested if suggested.is_dir() else Path.home()), type=str))
        self.path.setAccessibleName('分析目录')
        self.path.returnPressed.connect(self.start_scan)
        controls.addWidget(self.path, 1)
        choose = QPushButton('选择文件夹')
        choose.clicked.connect(self.choose_directory)
        controls.addWidget(choose)
        self.scan_button = QPushButton('开始分析')
        self.scan_button.setObjectName('primary')
        self.scan_button.clicked.connect(self.start_scan)
        controls.addWidget(self.scan_button)
        self.cancel_scan = QPushButton('取消扫描')
        self.cancel_scan.setEnabled(False)
        self.cancel_scan.clicked.connect(lambda: self.worker.requestInterruption() if self.worker else None)
        controls.addWidget(self.cancel_scan)
        scan_layout.addLayout(controls)
        self.trail = DirectoryTrail()
        self.trail.requested.connect(self.enter_directory)
        scan_layout.addWidget(self.trail)
        self.advanced = QWidget()
        options = QHBoxLayout(self.advanced)
        options.setContentsMargins(0, 8, 0, 0)
        self.top_n = QSpinBox()
        self.top_n.setRange(1, 100)
        self.top_n.setValue(self.settings.value('top_n', 10, type=int))
        self.minimum = QSpinBox()
        self.minimum.setRange(0, 1000000)
        self.minimum.setSuffix(' MiB')
        self.minimum.setValue(self.settings.value('min_mib', 0, type=int))
        self.timeout = QSpinBox()
        self.timeout.setRange(1, 300)
        self.timeout.setSuffix(' 秒')
        self.timeout.setValue(self.settings.value('timeout', 30, type=int))
        self.metric = QComboBox()
        for title, value in [('自动选择', 'auto'), ('已分配块', 'allocated'), ('逻辑大小', 'apparent')]:
            self.metric.addItem(title, value)
        self.metric.setCurrentIndex(max(0, self.metric.findData(self.settings.value('metric', 'auto', type=str))))
        for title, widget in [('排行条数', self.top_n), ('排行最小大小', self.minimum), ('统计口径', self.metric), ('时间预算', self.timeout)]:
            form = QFormLayout()
            form.addRow(title, widget)
            options.addLayout(form)
        self.advanced.hide()
        advanced_button.toggled.connect(self.advanced.setVisible)
        scan_layout.addWidget(self.advanced)
        outer.addWidget(scan_card)

        metrics = QHBoxLayout()
        self.metric_labels = []
        for title, caption in [('文件占用合计', '当前所选目录'), ('唯一文件', '硬链接去重后'), ('子目录', '扫描发现的目录'), ('分析耗时', '本次扫描时间')]:
            frame, layout = card()
            layout.addWidget(label(title, 'muted'))
            value = label('—', 'value')
            self.metric_labels.append(value)
            layout.addWidget(value)
            layout.addWidget(label(caption, 'muted'))
            metrics.addWidget(frame, 1)
        outer.addLayout(metrics)

        self.status = label('选择一个文件夹，开始第一次空间分析。', 'muted')
        self.status.setWordWrap(True)
        outer.addWidget(self.status)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        self.progress.hide()
        outer.addWidget(self.progress)
        self.tabs = QTabWidget()
        overview = QWidget()
        overview_layout = QVBoxLayout(overview)
        overview_layout.setContentsMargins(18, 16, 18, 14)
        charts = QHBoxLayout()
        types_column = QVBoxLayout()
        types_column.addWidget(label('空间类型分布', 'section'))
        self.type_chart = TypeChart()
        types_column.addWidget(self.type_chart, 1)
        charts.addLayout(types_column, 6)
        ranking_column = QVBoxLayout()
        ranking_column.addWidget(label('最大的五个文件', 'section'))
        self.ranking_chart = RankingChart()
        ranking_column.addWidget(self.ranking_chart, 1)
        charts.addLayout(ranking_column, 5)
        overview_layout.addLayout(charts, 1)
        self.insight = label('分析后可查看文件和子目录排行，选择记录即可打开所在位置。', 'muted')
        self.insight.setWordWrap(True)
        overview_layout.addWidget(self.insight)
        self.files = table(['文件名', '大小', '所在目录', '占比'])
        self.files_page = QSplitter(Qt.Horizontal)
        self.files_page.addWidget(self.files)
        details, details_layout = card()
        details.setMinimumWidth(180)
        details.setMaximumWidth(260)
        details_layout.addWidget(label('文件详情', 'section'))
        self.file_details = label('选择一条记录，查看完整路径和统计信息。', 'muted')
        self.file_details.setWordWrap(True)
        self.file_details.setTextInteractionFlags(Qt.TextSelectableByMouse)
        details_layout.addWidget(self.file_details)
        details_layout.addStretch()
        self.files_page.addWidget(details)
        self.files_page.setStretchFactor(0, 1)
        self.files.header().setStretchLastSection(False)
        self.files.header().setSectionResizeMode(0, QHeaderView.Interactive)
        self.files.setColumnWidth(0, 180)
        self.files.header().setSectionResizeMode(2, QHeaderView.Stretch)
        self.directories = table(['子目录', '占用', '完整路径'])
        self.directories.itemDoubleClicked.connect(lambda item, _: self.enter_directory(item.data(0, Qt.UserRole)))
        self.types = table(['扩展名', '文件数', '占用', '占比'])
        self.skipped = table(['路径', '原因', '说明'])
        for widget, title in [(overview, '分析概览'), (self.files_page, '大文件'), (self.directories, '子目录'), (self.types, '类型明细'), (self.skipped, '跳过项')]:
            self.tabs.addTab(widget, title)
        self.filter_panel = QWidget()
        filter_row = QHBoxLayout(self.filter_panel)
        filter_row.setContentsMargins(0, 0, 0, 0)
        self.search = QLineEdit()
        self.search.setPlaceholderText('在本次大文件排行中搜索文件名或路径')
        self.search.textChanged.connect(self.filter_files)
        filter_row.addWidget(self.search, 1)
        self.extension_filter = QComboBox()
        self.extension_filter.addItem('所有类型', '')
        self.extension_filter.currentIndexChanged.connect(self.filter_files)
        filter_row.addWidget(self.extension_filter)
        outer.addWidget(self.filter_panel)
        self.filter_panel.hide()
        self.tabs.currentChanged.connect(lambda _: self.filter_panel.setVisible(self.tabs.currentWidget() is self.files_page))
        outer.addWidget(self.tabs, 1)
        actions = QHBoxLayout()
        self.locate = QPushButton('打开所在文件夹')
        self.locate.setEnabled(False)
        self.locate.clicked.connect(self.open_location)
        self.files.itemSelectionChanged.connect(self.update_location)
        self.directories.itemSelectionChanged.connect(self.update_location)
        self.tabs.currentChanged.connect(self.update_location)
        actions.addWidget(self.locate)
        actions.addStretch()
        self.export = QPushButton('导出 JSON 报告')
        self.export.setEnabled(False)
        self.export.clicked.connect(self.export_report)
        actions.addWidget(self.export)
        self.html_export = QPushButton('导出 HTML 报告')
        self.html_export.setEnabled(False)
        self.html_export.clicked.connect(self.export_html)
        actions.addWidget(self.html_export)
        footer = QHBoxLayout()
        footer.addWidget(label('文件占用与实际可回收空间可能不同；目录元数据不计入合计。', 'muted'))
        footer.addStretch()
        footer.addWidget(label('第25组 · v1.5.6', 'muted'))
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(canvas)
        analysis = QWidget()
        analysis_layout = QVBoxLayout(analysis)
        analysis_layout.setContentsMargins(0, 0, 0, 8)
        analysis_layout.addWidget(scroll, 1)
        analysis_layout.addLayout(actions)
        analysis_layout.addLayout(footer)
        workspace = QWidget()
        workspace.setObjectName('canvas')
        columns = QHBoxLayout(workspace)
        columns.setContentsMargins(0, 0, 0, 0)
        self.navigation = QListWidget()
        self.navigation.addItems(['空间概览', '文件分析', '清理候选', '操作记录', '空间地图'])
        self.navigation.setFixedWidth(138)
        self.pages = QStackedWidget()
        self.capacity_page = CapacityPage(self.open_analysis, lambda: self.navigation.setCurrentRow(2))
        self.cleanup_page = CleanupPage()
        self.records_page = RecordsPage()
        self.map_page = SpaceMapPage()
        self.map_page.directory_requested.connect(self.enter_directory)
        self.map_page.choose_requested.connect(self.choose_map_directory)
        self.capacity_page.demo_ready.connect(self.demo_ready)
        self.cleanup_page.records_requested.connect(lambda: self.navigation.setCurrentRow(3))
        for page in (self.capacity_page, analysis, self.cleanup_page, self.records_page, self.map_page):
            self.pages.addWidget(page)
        self.navigation.currentRowChanged.connect(self.change_page)
        # Retain the existing page selection signal without displaying a sidebar.
        self.navigation.setParent(workspace)
        self.navigation.hide()
        columns.addWidget(self.pages, 1)
        self.setCentralWidget(workspace)
        self.build_desktop_controls()
        self.navigation.setCurrentRow(0)
        self.apply_theme()

    def build_desktop_controls(self):
        menu = self.menuBar()
        file_menu = menu.addMenu('文件(&F)')
        view_menu = menu.addMenu('查看(&V)')
        tools_menu = menu.addMenu('工具(&T)')
        help_menu = menu.addMenu('帮助(&H)')
        toolbar = self.addToolBar('常用操作')
        toolbar.setObjectName('mainToolbar')
        toolbar.setMovable(False)
        toolbar.setIconSize(QSize(18, 18))
        toolbar.setToolButtonStyle(Qt.ToolButtonTextOnly)
        def action(text, callback, icon=None, shortcut=None):
            item = QAction(text, self)
            if shortcut:
                item.setShortcut(shortcut)
            item.triggered.connect(callback)
            return item
        self.choose_action = action('选择文件夹', self.choose_and_scan, QStyle.SP_DirOpenIcon, 'Ctrl+O')
        self.start_action = action('开始扫描', self.toolbar_scan, QStyle.SP_MediaPlay, 'F5')
        self.stop_action = action('停止', lambda: self.worker.requestInterruption() if self.worker else None, QStyle.SP_MediaStop, 'Esc')
        self.stop_action.setEnabled(False)
        file_menu.addAction(self.choose_action)
        file_menu.addAction(self.start_action)
        file_menu.addAction(self.stop_action)
        file_menu.addSeparator()
        self.json_action = action('导出 JSON…', self.export_report)
        self.html_action = action('导出 HTML…', self.export_html, shortcut='Ctrl+E')
        self.json_action.setEnabled(False)
        self.html_action.setEnabled(False)
        file_menu.addAction(self.html_action)
        file_menu.addAction(self.json_action)
        file_menu.addSeparator()
        file_menu.addAction(action('退出', self.close, shortcut='Ctrl+Q'))
        for item in (self.choose_action, self.start_action, self.stop_action):
            toolbar.addAction(item)
        toolbar.addSeparator()
        self.page_actions = []
        self.page_group = QActionGroup(self)
        names = ['磁盘概览', '文件分析', '清理候选', '操作记录', '空间地图']
        icons = [QStyle.SP_DriveHDIcon, QStyle.SP_FileDialogDetailedView, QStyle.SP_TrashIcon, QStyle.SP_FileDialogInfoView, QStyle.SP_FileDialogContentsView]
        for index, (name, icon) in enumerate(zip(names, icons)):
            item = action(name, lambda checked=False, target=index: self.navigation.setCurrentRow(target), icon)
            item.setCheckable(True)
            self.page_group.addAction(item)
            self.page_actions.append(item)
            view_menu.addAction(item)
        for index in (0, 1, 4):
            toolbar.addAction(self.page_actions[index])
        toolbar.addSeparator()
        for index in (2, 3):
            toolbar.addAction(self.page_actions[index])
            tools_menu.addAction(self.page_actions[index])
        tools_menu.addSeparator()
        tools_menu.addAction(action('生成演示数据…', lambda: self.capacity_page.demo_button.click()))
        tools_menu.addAction(action('接入 Kylin Bot…', self.show_bot))
        themes_menu = view_menu.addMenu('外观')
        theme_group = QActionGroup(self)
        self.theme_actions = []
        for index in range(self.theme.count()):
            item = action(self.theme.itemText(index), lambda checked=False, target=index: self.theme.setCurrentIndex(target))
            item.setCheckable(True)
            item.setChecked(index == self.theme.currentIndex())
            theme_group.addAction(item)
            themes_menu.addAction(item)
            self.theme_actions.append(item)
        self.theme.currentIndexChanged.connect(lambda index: self.theme_actions[index].setChecked(True))
        help_menu.addAction(action('关于', lambda: QMessageBox.about(self, '关于磁盘空间诊断', 'openKylin 磁盘空间诊断与大文件定位\n第25组 · v1.5.6\n陈锦鸿、曾昭晟、吕海齐')))
        self.statusBar().showMessage('就绪 · 选择文件夹后开始扫描')

    def choose_and_scan(self):
        if self.worker is not None:
            return
        selected = QFileDialog.getExistingDirectory(self, '选择分析文件夹', self.path.text())
        if selected:
            self.enter_directory(selected)

    def toolbar_scan(self):
        if self.navigation.currentRow() != 4:
            self.navigation.setCurrentRow(1)
        self.start_scan()

    def change_page(self, index):
        self.pages.setCurrentIndex(index)
        if hasattr(self, 'page_actions'):
            self.page_actions[index].setChecked(True)
        if index == 0:
            self.capacity_page.refresh()
        elif index == 3:
            self.records_page.refresh()

    def open_analysis(self, path):
        self.path.setText(path)
        self.navigation.setCurrentRow(1)

    def demo_ready(self, path):
        self.settings.setValue('last_demo', path)
        if self.worker is not None or self.cleanup_page.worker is not None:
            QMessageBox.information(self, '演示数据已生成', '当前任务仍在进行。完成后可选择演示目录：\n' + path)
            return
        self.open_analysis(path)
        self.cleanup_page.path.setText(path)
        self.minimum.setValue(0)
        self.metric.setCurrentIndex(self.metric.findData('apparent'))
        self.status.setText('已生成约49MiB演示数据（含模拟旧时间戳），目录已选好，点击“开始分析”。清理页也已选择同一目录。')

    def enter_directory(self, value):
        if self.worker is not None:
            return
        path = Path(value)
        if not path.is_dir():
            QMessageBox.warning(self, '目录已变化', '目录已不存在或无法访问，请重新选择。')
            return
        self.path.setText(str(path))
        self.search.clear()
        self.extension_filter.setCurrentIndex(0)
        if self.navigation.currentRow() != 4:
            self.navigation.setCurrentRow(1)
        self.tabs.setCurrentIndex(0)
        self.start_scan()

    def choose_map_directory(self):
        if self.worker is not None:
            return
        selected = QFileDialog.getExistingDirectory(self, '选择空间地图目录', self.path.text())
        if selected:
            self.enter_directory(selected)

    def filter_files(self, *_):
        query = self.search.text().casefold()
        extension = self.extension_filter.currentData()
        for index in range(self.files.topLevelItemCount()):
            item = self.files.topLevelItem(index)
            path = item.data(0, Qt.UserRole) or ''
            item.setHidden(query not in path.casefold() or bool(extension and Path(path).suffix.lower() != extension))

    def export_html(self):
        if not self.report:
            return
        try:
            path, _ = QFileDialog.getSaveFileName(self, '保存独立 HTML 报告', str(Path.home() / 'disk-report.html'), 'HTML报告 (*.html)', options=QFileDialog.DontUseNativeDialog)
            if path:
                Path(path).write_text(render_html(self.report), encoding='utf-8')
                self.statusBar().showMessage('HTML报告已保存：' + path)
        except Exception as exc:
            QMessageBox.warning(self, '导出未完成', '未能保存HTML报告：\n' + str(exc))

    def apply_theme(self, *_):
        choice = self.theme.currentData()
        dark = choice == 'dark' or (choice == 'system' and QApplication.palette().color(QApplication.palette().Window).lightness() < 128)
        style, colors = stylesheet(dark)
        self.setStyleSheet(style)
        for chart in (self.type_chart, self.ranking_chart):
            chart.colors = colors
            chart.update()

    def changeEvent(self, event):
        if event.type() == QEvent.ApplicationPaletteChange and hasattr(self, 'theme'):
            QTimer.singleShot(0, self.apply_theme)
        super().changeEvent(event)

    def choose_directory(self):
        selected = QFileDialog.getExistingDirectory(self, '选择分析目录', self.path.text())
        if selected:
            self.path.setText(selected)

    def start_scan(self):
        if self.worker is not None:
            return
        self.report = None
        self.map_page.set_report(None)
        self.start_action.setEnabled(False)
        self.choose_action.setEnabled(False)
        self.stop_action.setEnabled(True)
        self.json_action.setEnabled(False)
        self.html_action.setEnabled(False)
        self.statusBar().showMessage('正在扫描：' + self.path.text())
        self.export.setEnabled(False)
        self.html_export.setEnabled(False)
        self.cancel_scan.setEnabled(True)
        self.trail.setEnabled(False)
        self.scan_button.setEnabled(False)
        self.progress.show()
        self.status.setText('正在分析… 达到时间预算时将返回已扫描的部分结果。')
        for widget in (self.files, self.directories, self.types, self.skipped):
            widget.clear()
        self.type_chart.set_report(None)
        self.ranking_chart.rows = []
        self.ranking_chart.update()
        self.insight.setText('正在读取文件元数据…')
        for value in self.metric_labels:
            value.setText('—')
        self.worker = ScanWorker({'path': self.path.text().strip(), 'top_n': self.top_n.value(),
            'min_size': self.minimum.value() * 1048576, 'metric': self.metric.currentData(), 'timeout': self.timeout.value(), 'map_limit': 10000}, self)
        self.worker.result_ready.connect(self.show_report)
        self.worker.progress_ready.connect(lambda p: self.status.setText('正在扫描 · {} 个目录项 · {} 个文件 · 已统计 {}'.format(p['entries'], p['files'], human_size(p['bytes']))))
        self.worker.failed.connect(self.show_error)
        self.worker.finished.connect(self.finish_scan)
        self.worker.start()

    def finish_scan(self):
        self.start_action.setEnabled(True)
        self.choose_action.setEnabled(True)
        self.stop_action.setEnabled(False)
        self.progress.hide()
        self.scan_button.setEnabled(True)
        self.cancel_scan.setEnabled(False)
        self.trail.setEnabled(True)
        self.worker.deleteLater()
        self.worker = None

    def show_error(self, message):
        self.statusBar().showMessage(message)
        self.status.setText(message)
        self.map_page.note.setText(message)
        self.insight.setText('请检查目录是否存在，以及当前账户是否有权访问。')
        QMessageBox.warning(self, '扫描未完成', message)

    def show_report(self, report):
        self.report = report
        self.map_page.set_report(report)
        self.trail.set_path(report['root'])
        for widget in (self.files, self.directories, self.types, self.skipped):
            widget.clear()
        for value, text in zip(self.metric_labels, [human_size(report['total_bytes']), str(report['files']), str(report['directories']), '{:.2f} 秒'.format(report['elapsed_seconds'])]):
            value.setText(text)
        total = report['total_bytes']
        for item in report['top_files']:
            path = Path(item['path'])
            row = ReportRow([path.name, human_size(item['bytes']), str(path.parent), '{:.1f}%'.format(item['bytes'] / total * 100 if total else 0)])
            row.setData(0, Qt.UserRole, item['path'])
            row.setData(1, Qt.UserRole + 1, item['bytes'])
            row.setData(3, Qt.UserRole + 1, item['bytes'])
            self.files.addTopLevelItem(row)
        for item in report['top_directories']:
            row = QTreeWidgetItem([Path(item['path']).name, human_size(item['bytes']), item['path']])
            row.setData(0, Qt.UserRole, item['path'])
            self.directories.addTopLevelItem(row)
        for item in report['types']:
            self.types.addTopLevelItem(QTreeWidgetItem([item['extension'], str(item['files']), human_size(item['bytes']), '{}%'.format(item['percent'])]))
        for item in report['skipped_details']:
            self.skipped.addTopLevelItem(QTreeWidgetItem([item['path'], item['code'], item['message']]))
        self.type_chart.set_report(report)
        self.ranking_chart.rows = report['top_files'][:5]
        self.ranking_chart.update()
        count = sum(report['skipped_counts'].values())
        basis = '已分配块' if report['metric'] == 'allocated' else '逻辑大小'
        self.status.setText('{} · {} · 跳过 {} 项 · 硬链接去重 {} 项'.format('部分完成' if report['status'] == 'partial' else '分析完成', basis, count, report['hardlinks_deduplicated']))
        self.status.setToolTip(report['root'])
        if report['top_files']:
            largest = report['top_files'][0]
            self.insight.setText('排行首位：{}，占用 {}。切换到“大文件”页可打开所在文件夹。'.format(Path(largest['path']).name, human_size(largest['bytes'])))
        else:
            self.insight.setText('没有符合排行条件的文件。空目录可换一个目录；已有文件时可降低“分析选项”中的最小大小。')
        self.export.setEnabled(True)
        self.html_export.setEnabled(True)
        self.json_action.setEnabled(True)
        self.html_action.setEnabled(True)
        self.statusBar().showMessage(self.status.text())
        self.files.setSortingEnabled(True)
        self.files.sortItems(1, Qt.DescendingOrder)
        old = self.extension_filter.currentData()
        self.extension_filter.clear()
        self.extension_filter.addItem('所有类型', '')
        for extension in sorted({Path(row['path']).suffix.lower() for row in report['top_files']}):
            if extension:
                self.extension_filter.addItem(extension, extension)
        self.extension_filter.setCurrentIndex(max(0, self.extension_filter.findData(old)))
        self.filter_files()
        self.update_location()

    def update_location(self, *_):
        widget = self.tabs.currentWidget()
        if widget is self.files_page:
            widget = self.files
        selected = self.files.currentItem()
        self.file_details.setText('{}\n\n大小：{}\n占比：{}\n\n完整路径：\n{}'.format(selected.text(0), selected.text(1), selected.text(3), selected.data(0, Qt.UserRole)) if selected else '选择一条记录，查看完整路径和统计信息。')
        self.locate.setEnabled(widget in (self.files, self.directories) and bool(widget.selectedItems()))

    def open_location(self):
        widget = self.tabs.currentWidget()
        if widget is self.files_page:
            widget = self.files
        if widget not in (self.files, self.directories) or not widget.selectedItems():
            return
        selected = Path(widget.selectedItems()[0].data(0, Qt.UserRole))
        directory = selected.parent if widget is self.files else selected
        if launch_directory(self, directory):
            self.statusBar().showMessage('已请求文件管理器打开：' + str(directory))

    def export_report(self):
        if self.report is None:
            return
        try:
            selected, _ = QFileDialog.getSaveFileName(self, '保存诊断报告', str(Path.home() / 'disk-report.json'), 'JSON报告 (*.json)', options=QFileDialog.DontUseNativeDialog)
            if selected:
                Path(selected).write_text(json.dumps(self.report, ensure_ascii=False, indent=2), encoding='utf-8')
                self.statusBar().showMessage('JSON报告已保存：' + selected)
        except Exception as exc:
            QMessageBox.warning(self, '导出未完成', '未能保存JSON报告：\n' + str(exc))

    def show_bot(self):
        dialog = QDialog(self)
        dialog.setWindowTitle('接入 Kylin Bot')
        dialog.resize(640, 400)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)
        layout.addWidget(label('让 Bot 调用磁盘诊断技能', 'section'))
        info = label('1  为当前用户安装 Skill\n2  在 Kylin Bot 中重新加载技能或重启应用，开启新对话\n3  发送下方请求，检查工具调用与报告', 'body')
        info.setWordWrap(True)
        layout.addWidget(info)
        target = Path.home() / '.kylinbot/workspace/skills/linux-disk-diagnose'
        state = label('检测到技能文件，尚未验证 Bot 调用。' if (target / 'SKILL.md').is_file() else '尚未安装到当前用户的 Kylin Bot 技能目录。', 'muted')
        state.setWordWrap(True)
        layout.addWidget(state)
        install = QPushButton('安装到当前用户')

        def install_skill():
            result = subprocess.run([sys.executable, str(ROOT / 'scripts/install_skill.py'), '--agent', 'kylin-bot'], capture_output=True, text=True, encoding='utf-8', errors='replace')
            state.setText((result.stdout + result.stderr).strip())

        install.clicked.connect(install_skill)
        layout.addWidget(install)
        prompt = '请使用 linux-disk-diagnose 技能，按逻辑大小分析 {}，找出最大的3个文件并说明类型占比。'.format(Path.home() / 'disk-diagnose-demo')
        request = label(prompt)
        request.setWordWrap(True)
        request.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(request)
        copy = QPushButton('复制示例请求')
        copy.clicked.connect(lambda: QApplication.clipboard().setText(prompt))
        layout.addWidget(copy)
        note = label('技能文件安装成功不代表 Bot 已调用成功。云端模型可能接收路径与报告，请先使用演示目录。', 'muted')
        note.setWordWrap(True)
        layout.addWidget(note)
        close = QPushButton('关闭')
        close.clicked.connect(dialog.accept)
        layout.addWidget(close)
        dialog.exec_()

    def closeEvent(self, event):
        if self.worker is not None or self.cleanup_page.worker is not None or self.records_page.worker is not None or self.capacity_page.worker is not None:
            QMessageBox.information(self, '扫描进行中', '请等待当前扫描返回结果后关闭窗口。')
            event.ignore()
        else:
            for key, value in [('path', self.path.text()), ('top_n', self.top_n.value()), ('min_mib', self.minimum.value()), ('timeout', self.timeout.value()), ('metric', self.metric.currentData()), ('theme', self.theme.currentData())]:
                self.settings.setValue(key, value)
            self.settings.sync()
            event.accept()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName('openKylin Disk Diagnose')
    app.setOrganizationName('CourseGroup26')
    window = DiskWindow()
    window.show()
    sys.exit(app.exec_())


if __name__ == '__main__':
    main()
