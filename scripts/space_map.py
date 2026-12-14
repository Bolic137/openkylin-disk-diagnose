"""Interactive native treemap: directory groups, file tiles, explicit other area."""
import hashlib
from html import escape
from pathlib import Path
from PyQt5.QtCore import Qt, QRectF, pyqtSignal
from PyQt5.QtGui import QColor, QPainter, QPen
from PyQt5.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QToolTip, QMessageBox, QMenu, QApplication, QStyle, QLabel
from desktop_design import label
from disk_diagnose import human_size
from treemap_layout import visible_children, layout
from folder_launcher import launch_directory

PALETTE = ['#B5D8CB', '#ABC9DD', '#D4CEEB', '#BAC8E5', '#A9D4D0', '#C0D9E6', '#C6D5CF', '#CDD5E8']
KNOWN = {'.txt': 0, '.mp4': 1, '.zip': 2, '.pdf': 3, '.deb': 4, '.iso': 5, '.rpm': 6, '.appimage': 7}


def tile_color(node):
    if node['kind'] == 'other':
        return QColor('#D6DEDA')
    suffix = Path(node['path']).suffix.lower()
    index = KNOWN.get(suffix, hashlib.blake2b(suffix.encode('utf-8', errors='replace'), digest_size=1).digest()[0] % len(PALETTE))
    return QColor(PALETTE[index])


class SpaceMap(QWidget):
    selected = pyqtSignal(dict)
    directory_requested = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.root = None
        self.hits = []
        self.selection = None
        self.hover = None
        self.setMinimumSize(420, 340)
        self.setMouseTracking(True)
        self.setAccessibleName('文件与目录占用矩形空间图')

    def set_report(self, report):
        self.root = report.get('space_map', {}).get('root') if report else None
        self.selection = self.hover = None
        self.hits = []
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        self.hits = []
        if not self.root or not self.root['bytes']:
            painter.setPen(self.palette().color(self.palette().WindowText))
            painter.drawText(self.rect(), Qt.AlignCenter, '暂无可绘制的占用数据\n请先分析一个含文件的目录。')
            return
        def draw(parent, rect, depth):
            for node, box in layout(visible_children(parent, 60), rect.x(), rect.y(), rect.width(), rect.height()):
                tile = QRectF(*box).adjusted(2, 2, -2, -2)
                if tile.width() <= 0 or tile.height() <= 0:
                    continue
                self.hits.append((node, tile))
                color = QColor('#E1E8E4') if node['kind'] == 'directory' else tile_color(node)
                if node is self.hover:
                    color = color.lighter(106)
                painter.setPen(Qt.NoPen)
                painter.setBrush(color)
                painter.drawRoundedRect(tile, 5, 5)
                painter.setPen(QColor('#253D48'))
                name = node.get('name') or Path(node['path']).name
                if node['kind'] == 'directory' and depth < 2 and len(self.hits) < 500 and tile.width() > 90 and tile.height() > 75 and node.get('children'):
                    title = painter.fontMetrics().elidedText('/ ' + name, Qt.ElideMiddle, max(0, int(tile.width()) - 14))
                    painter.drawText(tile.adjusted(7, 2, -7, 0), Qt.AlignTop | Qt.AlignLeft, title)
                    draw(node, tile.adjusted(2, 25, -2, -2), depth + 1)
                elif tile.width() > 55 and tile.height() > 25:
                    title = painter.fontMetrics().elidedText(name, Qt.ElideMiddle, max(0, int(tile.width()) - 14))
                    painter.drawText(tile.adjusted(7, 5, -7, -4), Qt.AlignTop | Qt.AlignLeft, title)
                    if tile.height() > 52:
                        painter.drawText(tile.adjusted(7, 27, -7, -4), Qt.AlignTop | Qt.AlignLeft, human_size(node['bytes']))
                if node is self.selection:
                    painter.setBrush(Qt.NoBrush)
                    painter.setPen(QPen(QColor('#278678'), 2))
                    painter.drawRect(tile.adjusted(2, 2, -2, -2))
        draw(self.root, QRectF(self.rect()).adjusted(2, 2, -2, -2), 0)

    def hit(self, point):
        return next((node for node, rect in reversed(self.hits) if rect.contains(point)), None)

    def mouseMoveEvent(self, event):
        node = self.hit(event.pos())
        if node is not self.hover:
            self.hover = node
            self.update()
        if node:
            text = '{}\n{} · {:.2f}%'.format(node.get('name') or node['path'], human_size(node['bytes']), node['bytes'] / self.root['bytes'] * 100)
            QToolTip.showText(event.globalPos(), '<qt>' + escape(text).replace('\n', '<br>') + '</qt>', self)
        else:
            QToolTip.hideText()

    def leaveEvent(self, event):
        self.hover = None
        self.update()
        QToolTip.hideText()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.selection = self.hit(event.pos())
            self.selected.emit(self.selection or {})
            self.update()

    def mouseDoubleClickEvent(self, event):
        node = self.hit(event.pos())
        if event.button() == Qt.LeftButton and node and node['kind'] == 'directory':
            self.directory_requested.emit(node['path'])


class SpaceMapPage(QWidget):
    directory_requested = pyqtSignal(str)
    choose_requested = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.report = None
        self.selection = {}
        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 22, 24, 18)
        title = QHBoxLayout()
        title.addWidget(label('空间地图', 'title'))
        title.addStretch()
        self.up = QPushButton('上一级')
        self.up.setEnabled(False)
        self.up.clicked.connect(self.go_up)
        title.addWidget(self.up)
        choose = QPushButton('选择目录分析')
        choose.setObjectName('primary')
        choose.clicked.connect(lambda: self.choose_requested.emit())
        title.addWidget(choose)
        outer.addLayout(title)
        location = QHBoxLayout()
        location.setSpacing(8)
        folder_icon = QLabel()
        folder_icon.setPixmap(self.style().standardIcon(QStyle.SP_DirIcon).pixmap(24, 24))
        location.addWidget(folder_icon)
        self.ancestors = QPushButton('…')
        self.ancestors.setFixedWidth(36)
        self.ancestors.setToolTip('跳转到上层文件夹')
        self.ancestor_menu = QMenu(self)
        self.ancestors.setMenu(self.ancestor_menu)
        self.ancestors.setEnabled(False)
        location.addWidget(self.ancestors)
        location.addWidget(label('›', 'muted'))
        self.parent_button = QPushButton('上层文件夹')
        self.parent_button.setEnabled(False)
        self.parent_button.clicked.connect(self.go_up)
        location.addWidget(self.parent_button)
        location.addWidget(label('›', 'muted'))
        self.root_label = label('请先选择文件夹')
        self.root_label.setStyleSheet('font-weight: 600;')
        location.addWidget(self.root_label)
        location.addStretch()
        self.copy_path = QPushButton('复制路径')
        self.copy_path.setEnabled(False)
        self.copy_path.clicked.connect(lambda: QApplication.clipboard().setText(self.report['root']) if self.report else None)
        location.addWidget(self.copy_path)
        outer.addLayout(location)
        self.note = label('面积表示占用，颜色区分文件类型；双击目录标题可继续分析。灰色为其他/未展开内容。', 'muted')
        self.note.setWordWrap(True)
        outer.addWidget(self.note)
        legend = QHBoxLayout()
        for extension in ('.mp4', '.zip', '.pdf', '.txt', '.deb', '.iso'):
            chip = label('● ' + extension)
            chip.setStyleSheet('color: ' + tile_color({'kind': 'file', 'path': 'sample' + extension}).darker(160).name() + '; font-weight: 600;')
            legend.addWidget(chip)
        legend.addStretch()
        outer.addLayout(legend)
        self.map = SpaceMap()
        self.map.selected.connect(self.show_selection)
        self.map.directory_requested.connect(self.directory_requested.emit)
        outer.addWidget(self.map, 1)
        self.details = label('点击图块查看完整路径和大小。')
        self.details.setWordWrap(True)
        self.details.setTextInteractionFlags(Qt.TextSelectableByMouse)
        outer.addWidget(self.details)
        self.locate = QPushButton('打开所选项所在文件夹')
        self.locate.setEnabled(False)
        self.locate.clicked.connect(self.open_location)
        outer.addWidget(self.locate, 0, Qt.AlignLeft)

    def set_report(self, report):
        self.report = report
        self.map.set_report(report)
        self.show_selection({})
        path = Path(report['root']) if report else None
        self.root_label.setText(self.root_label.fontMetrics().elidedText(path.name or path.anchor, Qt.ElideMiddle, 330) if path else '请选择文件夹，或等待当前扫描完成')
        self.root_label.setToolTip(str(path) if path else '')
        self.copy_path.setEnabled(bool(path))
        self.parent_button.setEnabled(bool(path and path.parent != path))
        self.parent_button.setText(self.parent_button.fontMetrics().elidedText(path.parent.name or path.parent.anchor, Qt.ElideMiddle, 130) if path else '上层文件夹')
        self.parent_button.setToolTip(str(path.parent) if path else '')
        self.ancestor_menu.clear()
        self.ancestors.setEnabled(bool(path and path.parent != path))
        if path:
            for ancestor in reversed(path.parents):
                action = self.ancestor_menu.addAction(ancestor.name.replace('&', '&&') or ancestor.anchor)
                action.setToolTip(str(ancestor))
                action.triggered.connect(lambda checked=False, target=str(ancestor): self.directory_requested.emit(target))
        self.up.setEnabled(bool(report and Path(report['root']).parent != Path(report['root'])))
        if report:
            self.note.setText('{}  ·  {}  ·  {} 个文件  ·  {}'.format('部分结果' if report['status'] == 'partial' else '扫描完成', human_size(report['total_bytes']), report['files'], '逻辑大小' if report['metric'] == 'apparent' else '已分配块') + ('  ·  索引已达上限，其余占用已汇总' if report.get('space_map', {}).get('limited') else ''))
        else:
            self.note.setText('通过右上角“选择目录分析”更换文件夹。')

    def go_up(self):
        if self.report:
            self.directory_requested.emit(str(Path(self.report['root']).parent))

    def show_selection(self, node):
        self.selection = node
        self.locate.setEnabled(bool(node.get('path')))
        self.details.setText('{}\n{} · {:.2f}%'.format(node.get('name') or node['path'], human_size(node['bytes']), node['bytes'] / self.report['total_bytes'] * 100 if self.report and self.report['total_bytes'] else 0) if node else '点击查看详情 · 双击目录标题进入 · 灰色表示其他 / 未展开内容')

    def open_location(self):
        node = self.selection
        if not node.get('path'):
            return
        path = Path(node['path'])
        folder = path if node['kind'] == 'directory' else path.parent
        launch_directory(self, folder)
