"""Qt-painted charts and light/dark design tokens; no web dependencies."""
from pathlib import Path
from PyQt5.QtCore import Qt, QRectF
from PyQt5.QtGui import QColor, QPainter, QPen, QFont
from PyQt5.QtWidgets import QLabel, QFrame, QVBoxLayout, QWidget

COLORS = ['#14b8a6', '#5b8def', '#a78bfa', '#f5b95f', '#f28b9b', '#94a3b8']


def label(text='', role='body'):
    widget = QLabel(text)
    widget.setTextFormat(Qt.PlainText)
    widget.setProperty('role', role)
    return widget


def card():
    frame = QFrame()
    frame.setObjectName('card')
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(20, 16, 20, 16)
    layout.setSpacing(8)
    return frame, layout


def stylesheet(dark):
    c = ({'bg': '#121c28', 'card': '#1c2938', 'text': '#e6edf5', 'muted': '#9aafc3',
          'border': '#304256', 'input': '#152230', 'hover': '#26394b', 'soft': '#143d3c'} if dark else
         {'bg': '#f8f9f4', 'card': '#ffffff', 'text': '#223c34', 'muted': '#7c8a80',
          'border': '#e2e7dd', 'input': '#ffffff', 'hover': '#edf1e8', 'soft': '#e4f1e5'})
    style = '''
QMainWindow, QWidget#canvas {background: BG;}
QMenuBar {background: CARD; color: TEXT; border-bottom: 1px solid BORDER; padding: 2px 6px;}
QMenuBar::item {padding: 5px 12px; background: transparent;}
QMenuBar::item:selected, QMenu::item:selected {background: SOFT; color: TEXT;}
QMenu {background: CARD; color: TEXT; border: 1px solid BORDER; padding: 5px;}
QMenu::item {padding: 7px 30px 7px 24px;}
QMenu::item:disabled {color: MUTED;}
QMenu::separator {height: 1px; background: BORDER; margin: 4px 8px;}
QToolBar {background: CARD; border: none; border-bottom: 1px solid BORDER; padding: 5px 8px; spacing: 3px;}
QToolBar QToolButton {border-radius: 3px; padding: 6px 9px;}
QToolBar QToolButton:checked {background: SOFT; border: 1px solid BORDER;}
QToolBar::separator {background: BORDER; width: 1px; margin: 4px 8px;}
QStatusBar {background: CARD; color: MUTED; border-top: 1px solid BORDER; font-size: 12px;}
QWidget {color: TEXT; font-size: 14px;}
QLabel {background: transparent; border: none;}
QFrame#card {background: transparent; border: none;}
QLabel[role="title"] {font-size: 26px; font-weight: 700;}
QLabel[role="section"] {font-size: 16px; font-weight: 600;}
QLabel[role="value"] {font-size: 30px; font-weight: 600;}
QLabel[role="hero"] {font-size: 48px; font-weight: 600; letter-spacing: -1px;}
QLabel[role="eyebrow"] {color: MUTED; font-size: 12px; letter-spacing: 2px;}
QLabel[role="muted"] {color: MUTED; font-size: 12px;}
QLabel[role="badge"] {background: SOFT; color: #119b87; padding: 5px 12px; border-radius: 11px; font-size: 12px;}
QLineEdit, QSpinBox, QComboBox {background: INPUT; border: 1px solid BORDER; border-radius: 7px; padding: 7px 9px; min-height: 19px; selection-background-color: #168b80;}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus {border: 1px solid #14a58e;}
QPushButton, QToolButton {background: transparent; border: 1px solid transparent; border-radius: 7px; padding: 8px 14px;}
QPushButton:hover, QToolButton:hover {background: HOVER;}
QPushButton#primary {background: #0f8e7d; color: white; border: 1px solid #0f8e7d; font-weight: 600;}
QPushButton#primary:hover {background: #087869;}
QPushButton:disabled {color: MUTED; background: INPUT; border-color: BORDER;}
QTabWidget::pane {background: transparent; border: none; border-top: 1px solid BORDER; top: -1px;}
QTabBar::tab {background: transparent; color: MUTED; padding: 11px 16px; margin: 0px 8px 0px 0px; border-bottom: 2px solid transparent;}
QTabBar::tab:selected {background: transparent; color: #119b87; font-weight: 600; border-bottom: 2px solid #0f8e7d;}
QTabBar::tab:hover {background: HOVER;}
QTreeWidget {background: CARD; border: none; alternate-background-color: INPUT; outline: none; border-radius: 10px;}
QTreeWidget::item {padding: 9px 6px; border-bottom: 1px solid BORDER;}
QTreeWidget::item:selected {background: SOFT; color: TEXT;}
QTreeView::indicator {width: 18px; height: 18px; border: 1px solid #82988e; border-radius: 3px; background: INPUT; margin: 3px;}
QTreeView::indicator:checked {background: #0f8e7d; border-color: #0f8e7d; image: url(CHECK_ICON);}
QTreeView::indicator:unchecked:hover {border: 2px solid #0f8e7d;}
QHeaderView::section {background: transparent; color: MUTED; border: none; border-bottom: 1px solid BORDER; padding: 10px 6px; font-weight: 500;}
QScrollArea {border: none; background: transparent;}
QWidget#trailStrip {background: BG;}
QWidget#trailStrip QPushButton {background: transparent; border: none; padding: 5px 8px; font-size: 12px;}
QWidget#trailStrip QPushButton:hover {background: HOVER;}
QWidget#trailStrip QPushButton:disabled {color: MUTED; background: transparent; border: none;}
QScrollBar:horizontal {background: transparent; height: 5px; border: none;}
QScrollBar::handle:horizontal {background: BORDER; border-radius: 2px; min-width: 24px;}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {width: 0px;}
QScrollBar:vertical {background: INPUT; width: 8px; border: none;}
QScrollBar::handle:vertical {background: BORDER; border-radius: 4px; min-height: 24px;}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {height: 0px;}
QProgressBar {background: BORDER; border: none; height: 4px; border-radius: 2px;}
QProgressBar::chunk {background: #14b8a6; border-radius: 2px;}
QDialog {background: BG;}
QWidget#sidebar {background: #17362f;}
QLabel#brand {color: #f0f5ec; font-size: 21px; font-weight: 600;}
QLabel#brandSubtitle {color: #9bb7ac; font-size: 10px; letter-spacing: 2px;}
QListWidget {background: transparent; color: #bdd0c4; border: none; outline: none; padding: 12px 6px;}
QListWidget::item {padding: 14px 10px; margin: 4px; border-radius: 8px;}
QListWidget::item:selected {background: #31554a; color: #ffffff; font-weight: 600;}
QListWidget::item:hover {background: #28483e;}
'''
    for token, value in [('BORDER', c['border']), ('MUTED', c['muted']), ('INPUT', c['input']),
                         ('HOVER', c['hover']), ('TEXT', c['text']), ('CARD', c['card']), ('SOFT', c['soft']), ('BG', c['bg'])]:
        style = style.replace(token, value)
    style = style.replace('CHECK_ICON', (Path(__file__).resolve().parents[1] / 'assets/icon/check.svg').as_posix())
    style = style.replace('#119b87', '#5eead4' if dark else '#0b7566')
    return style, c


class TypeChart(QWidget):
    def __init__(self):
        super().__init__()
        self.report = None
        self.colors = stylesheet(False)[1]
        self.setMinimumSize(360, 216)
        self.setAccessibleName('文件类型占比图')

    def set_report(self, report):
        self.report = report
        self.setAccessibleDescription('分析完成，共{}个文件'.format(report['files']) if report else '尚未分析')
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        side = min(174, self.height() - 36)
        rect = QRectF(18, (self.height() - side) / 2, side, side)
        painter.setPen(QPen(QColor(self.colors['border']), 18))
        painter.drawEllipse(rect.adjusted(10, 10, -10, -10))
        groups = []
        if self.report and self.report['total_bytes']:
            groups = [(item['extension'], item['bytes']) for item in self.report['types'][:5]]
            other = self.report['total_bytes'] - sum(size for _, size in groups)
            if other > 0:
                groups.append(('其他', other))
        total = self.report['total_bytes'] if self.report else 0
        angle = 90 * 16
        for index, (_, size) in enumerate(groups):
            span = round(size / total * 360 * 16)
            painter.setPen(QPen(QColor(COLORS[index]), 18))
            painter.drawArc(rect.adjusted(10, 10, -10, -10), angle, -span)
            angle -= span
        painter.setPen(QColor(self.colors['text']))
        font = QFont(self.font())
        font.setPixelSize(24)
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(rect.adjusted(0, -10, 0, -10), Qt.AlignCenter, str(self.report['files']) if self.report else '—')
        font.setPixelSize(12)
        font.setBold(False)
        painter.setFont(font)
        painter.setPen(QColor(self.colors['muted']))
        painter.drawText(rect.adjusted(0, 34, 0, 34), Qt.AlignCenter, '唯一文件')
        x = rect.right() + 28
        width = self.width() - x - 20
        if not groups:
            painter.drawText(QRectF(x, 50, width, 120), Qt.AlignLeft | Qt.AlignVCenter | Qt.TextWordWrap,
                             '暂无类型数据\n选择目录并开始分析，即可查看空间分布。')
        for index, (name, size) in enumerate(groups):
            y = 18 + index * 32
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(COLORS[index]))
            painter.drawEllipse(QRectF(x, y + 5, 8, 8))
            painter.setPen(QColor(self.colors['text']))
            painter.drawText(QRectF(x + 18, y, width - 72, 20), Qt.AlignVCenter,
                             painter.fontMetrics().elidedText(name, Qt.ElideRight, max(20, int(width - 76))))
            painter.drawText(QRectF(self.width() - 80, y, 60, 20), Qt.AlignRight | Qt.AlignVCenter, '{:.1f}%'.format(size / total * 100))


class RankingChart(QWidget):
    def __init__(self):
        super().__init__()
        self.rows = []
        self.colors = stylesheet(False)[1]
        self.setMinimumSize(280, 216)
        self.setAccessibleName('占用最大的五个文件')

    def paintEvent(self, event):
        from disk_diagnose import human_size
        from pathlib import Path
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        if not self.rows:
            painter.setPen(QColor(self.colors['muted']))
            painter.drawText(self.rect().adjusted(12, 0, -12, 0), Qt.AlignCenter, '分析后显示大文件排行')
        maximum = max((row['bytes'] for row in self.rows), default=1) or 1
        for index, row in enumerate(self.rows):
            y = 14 + index * 40
            painter.setPen(QColor(self.colors['text']))
            painter.drawText(QRectF(12, y, self.width() - 106, 20), Qt.AlignVCenter,
                             painter.fontMetrics().elidedText(Path(row['path']).name, Qt.ElideMiddle, max(30, self.width() - 110)))
            painter.setPen(QColor(self.colors['muted']))
            painter.drawText(QRectF(self.width() - 92, y, 80, 20), Qt.AlignVCenter | Qt.AlignRight, human_size(row['bytes']))
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(self.colors['border']))
            painter.drawRoundedRect(QRectF(12, y + 25, self.width() - 24, 5), 2.5, 2.5)
            painter.setBrush(QColor(COLORS[0]))
            painter.drawRoundedRect(QRectF(12, y + 25, (self.width() - 24) * row['bytes'] / maximum, 5), 2.5, 2.5)
