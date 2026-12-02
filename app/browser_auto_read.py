"""Read once after an embedded browser window opens."""

from PySide6.QtCore import QObject, Qt, QTimer


AUTO_READ_SECONDS = 15


class BrowserAutoRead(QObject):
    def __init__(self, parent, can_read, read):
        super().__init__(parent)
        self.can_read = can_read
        self.read = read
        self.pending = False
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.setInterval(AUTO_READ_SECONDS * 1000)
        self.timer.timeout.connect(self.page_ready)

    def window_opened(self):
        self.pending = True
        self.timer.start()

    def page_ready(self):
        if self.pending and not self.timer.isActive() and self.can_read():
            self.pending = False
            self.read()

    def stop(self):
        self.timer.stop()
        self.pending = False
