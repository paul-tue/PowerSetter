from PyQt5 import QtCore
import numpy as np

class ClosedLoopController(QtCore.QObject):
    finished = QtCore.pyqtSignal(float)
    failed = QtCore.pyqtSignal(str)

    # iteration, angle, B_target, B_measured
    progress = QtCore.pyqtSignal(int, float, float, float)

    def __init__(self, polarizer, powermeter, calibration, parent=None):
        super().__init__(parent)

        self.polarizer = polarizer
        self.powermeter = powermeter
        self.calibration = calibration

        self.max_iter = 3
        self.tol = 0.005
        self._B_target = None

    def run(self, start_angle, wavelength):
        angle = float(start_angle)
        self._B_target = None

        for i in range(self.max_iter):

            _, B_measured, _ = self.powermeter.read_buffer(
                channel="B",
                buff_size=200,
                wavelength=wavelength
            )

            if B_measured < 300e-9:
                self.failed.emit("Powermeter signal too low")
                return

            if self._B_target is None:
                self._B_target = self.calibration.fit_poly_b(angle)

            B_target = self._B_target
            error = B_target - B_measured

            # emit progress BEFORE correction
            self.progress.emit(i + 1, angle, B_target, B_measured)

            if abs(error) < self.tol * B_target:
                self.finished.emit(angle)
                return

            new_angle = self.calibration.refine_angle_with_feedback(
                angle, B_target, B_measured
            )
            new_angle = float(np.clip(new_angle, 0, 45))

            self.polarizer.move_to(new_angle)
            angle = new_angle

        self.finished.emit(angle)