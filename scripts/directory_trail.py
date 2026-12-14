"""Clickable directory navigation; labels remain literal filenames."""
from pathlib import Path
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import QWidget, QHBoxLayout, QPushButton, QScrollArea, QSizePolicy
from desktop_design import label


class DirectoryTrail(QWidget):
    requested = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.current = None
        self.buttons = []
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.up = QPushButton('上一级')
        self.up.setEnabled(False)
        self.up.clicked.connect(lambda: self.requested.emit(str(self.current.parent)) if self.current else None)
        layout.addWidget(self.up)
        scroll = QScrollArea()
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setFixedHeight(52)
        strip = QWidget()
        strip.setObjectName('trailStrip')
        strip.setAutoFillBackground(False)
        self.crumbs = QHBoxLayout(strip)
        self.crumbs.setContentsMargins(0, 0, 0, 0)
        self.crumbs.setSpacing(1)
        scroll.setWidget(strip)
        scroll.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        layout.addWidget(scroll, 1)

    def set_path(self, value):
        path = Path(value)
        self.current = path
        self.up.setEnabled(path.parent != path)
        while self.crumbs.count():
            item = self.crumbs.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        chain = list(reversed([path] + list(path.parents)))
        home = Path.home()
        if home in chain:
            chain = chain[chain.index(home):]
        self.buttons = []
        for index, ancestor in enumerate(chain):
            if index:
                self.crumbs.addWidget(label('›', 'muted'))
            name = '主文件夹' if ancestor == home else ancestor.name or ancestor.anchor
            button = QPushButton(name.replace('&', '&&'))
            button.setAccessibleName(str(ancestor))
            button.setEnabled(ancestor != path)
            button.clicked.connect(lambda _, target=str(ancestor): self.requested.emit(target))
            self.buttons.append(button)
            self.crumbs.addWidget(button)
        self.crumbs.addStretch()
