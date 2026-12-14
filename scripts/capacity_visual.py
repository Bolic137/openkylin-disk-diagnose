"""A native painted capacity dial; every displayed value comes from disk_usage."""
from PyQt5.QtCore import Qt, QRectF
from PyQt5.QtGui import QColor, QFont, QPainter, QPen
from PyQt5.QtWidgets import QWidget, QApplication


class CapacityDial(QWidget):
    def __init__(self):
        super().__init__()
        self.used_ratio = 0
        self.setMinimumSize(290, 290)
        self.setAccessibleName('磁盘已用容量比例')

    def set_usage(self, used, total):
        self.used_ratio = min(1, max(0, used / total)) if total else 0
        self.setAccessibleDescription('已用 {:.1f}%'.format(self.used_ratio * 100))
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        diameter = min(self.width(), self.height()) - 54
        ring = QRectF((self.width() - diameter)/2, (self.height() - diameter)/2, diameter, diameter)
        dark = self.palette().color(self.palette().WindowText).lightness() > 160
        muted = QColor('#9aafac' if dark else '#849185')
        p.setPen(QPen(QColor('#30463e' if dark else '#e6ecdf'), 22))
        p.drawArc(ring, 225*16, -270*16)
        pen = QPen(QColor('#168e73'), 22)
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        span = round(270*16*self.used_ratio)
        if span:
            p.drawArc(ring, 225*16, -span)
        # Small drive glyph and dial labels, painted rather than boxed controls.
        center = ring.center()
        p.setPen(QPen(QColor('#5c8a73'), 2))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(center.x()-20, center.y()-67, 40, 26), 5, 5)
        p.drawLine(int(center.x()-15), int(center.y()-49), int(center.x()+15), int(center.y()-49))
        font = QFont(self.font())
        font.setPixelSize(49)
        font.setWeight(QFont.DemiBold)
        p.setFont(font)
        p.setPen(QColor('#e5eee7' if dark else '#234a3c'))
        p.drawText(ring.adjusted(0, -6, 0, -6), Qt.AlignCenter, '{:.0f}%'.format(self.used_ratio*100))
        font.setPixelSize(13)
        font.setWeight(QFont.Normal)
        p.setFont(font)
        p.setPen(muted)
        p.drawText(ring.adjusted(0, 66, 0, 66), Qt.AlignCenter, '磁盘已使用')
        p.drawText(QRectF(ring.left()-6, ring.bottom()-6, 60, 22), Qt.AlignLeft, '0%')
        p.drawText(QRectF(ring.right()-54, ring.bottom()-6, 60, 22), Qt.AlignRight, '100%')
