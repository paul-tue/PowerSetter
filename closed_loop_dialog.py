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

        self.abort_button = QtWidgets.QPushButton("Abort")
        self.abort_button.setToolTip(
            "Stop the rotational stage and end the closed loop"
        )

        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(self.text)
        layout.addWidget(self.progress)
        layout.addWidget(self.power_label)
        layout.addStretch()
        layout.addWidget(self.abort_button)

    def reject(self):
        """
        Escape and the window cross must not leave the loop running unattended,
        so both do what the abort button does and the dialog stays open until
        the loop confirms. The handlers close it for real with done().
        """
        if self.abort_button.isEnabled():
            self.abort_button.click()
