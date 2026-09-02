from pathlib import Path
from PyQt5 import QtCore
import logging
import traceback


class CalibrationWorker(QtCore.QObject):
    progress = QtCore.pyqtSignal(int, int, float)
    finished = QtCore.pyqtSignal(Path)
    error = QtCore.pyqtSignal(str)
    cancelled = QtCore.pyqtSignal()

    def __init__(self, calibration, wavelength, polarizer, powermeter):
        super().__init__()
        self.calibration = calibration
        self.wavelength = wavelength
        self.polarizer = polarizer
        self.powermeter = powermeter
        self._cancel = False
        self.log = logging.getLogger("PowerControl")

    def cancel(self):
        self._cancel = True

    def run(self):
        try:
            filename = self.calibration.record(
                wavelength=self.wavelength,
                polarizer=self.polarizer,
                powermeter=self.powermeter,
                progress_callback=self._progress_wrapper,
                cancel_flag=lambda: self._cancel
            )

            if self._cancel:
                self.cancelled.emit()
            else:
                self.finished.emit(filename)

        except Exception as e:
            # str(e) alone loses the call site, keep the traceback in the log
            self.log.error(
                f"Calibration worker aborted:\n{traceback.format_exc()}"
            )
            self.error.emit(str(e))

    def _progress_wrapper(self, i, total, angle):
        if not self._cancel:
            self.progress.emit(i, total, angle)