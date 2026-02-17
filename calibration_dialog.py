from PyQt5 import QtWidgets

class CalibrationDialog(QtWidgets.QDialog):
    def __init__(self, parent=None, total_steps=16):
        super().__init__(parent)
        self.setWindowTitle("Waveplate to power calibration")
        self.setModal(True)
        self.resize(500, 300)

        self.text = QtWidgets.QLabel(
            "<b>Make sure:</b><br>"
            "&bull; Both powermeters are connected (<i>A + B</i>)<br>"
            "&bull; Powermeter A (wand-style sensor) is installed in the correct setup<br>"
            "&bull; Setup is protected from any straylight<br>"
            "&bull; <b>Laser is set to the selected wavelength</b><br><br>"
            "This calibration will take roughly <b>5 minutes</b>.\n"
            "Any change to illumination can have an impact on the calibration accuracy!\n\n"
            "When ready, press <i>Start</i> to begin calibration."
        )
        self.text.setWordWrap(True)

        self.progress = QtWidgets.QProgressBar()
        self.progress.setRange(0, total_steps)
        self.progress.setValue(0)

        self.button = QtWidgets.QPushButton("Start calibration")

        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(self.text)
        layout.addWidget(self.progress)
        layout.addStretch()
        layout.addWidget(self.button)