from PyQt5 import QtWidgets

class ClosedLoopDialog(QtWidgets.QDialog):
    def __init__(self, parent=None, max_iter=3):
        super().__init__(parent)

        self.setWindowTitle("Closed-loop power stabilization")
        self.setModal(True)
        self.resize(400, 200)

        self.text = QtWidgets.QLabel("Starting closed loop...")
        self.text.setWordWrap(True)

        self.progress = QtWidgets.QProgressBar()
        self.progress.setRange(0, max_iter)
        self.progress.setValue(0)

        self.power_label = QtWidgets.QLabel("B target: —\nB measured: —")

        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(self.text)
        layout.addWidget(self.progress)
        layout.addWidget(self.power_label)