from PyQt5 import QtCore
import logging
import traceback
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
        self.log = logging.getLogger("PowerControl")

    def run(self, start_angle, wavelength):
        angle = float(start_angle)
        self._B_target = None

        self.log.info(
            f"Closed loop started | start angle={angle:.2f}° | {wavelength} nm"
        )
        self.powermeter.reset_stats()

        for i in range(self.max_iter):

            self.log.info(
                f"Closed loop iteration {i + 1}/{self.max_iter} | "
                f"angle={angle:.2f}° | reading B"
            )
            try:
                _, B_measured, _ = self.powermeter.read_buffer(
                    channel="B",
                    buff_size=200,
                    wavelength=wavelength
                )
            except Exception as e:
                # without this the exception escapes the worker thread, no
                # dialog is ever closed and nothing is written to the log
                self.log.error(
                    f"Closed loop iteration {i + 1}/{self.max_iter} | "
                    f"angle={angle:.2f}° | channel B read failed:\n"
                    f"{traceback.format_exc()}"
                )
                self.powermeter.log_summary(
                    f"closed loop aborted at {angle:.2f}deg")
                self.failed.emit(f"Powermeter read failed: {e}")
                return

            if B_measured < 300e-9:
                self.log.warning(
                    f"Closed loop aborted | signal too low | "
                    f"B={B_measured * 1e9:.1f} nW at {angle:.2f}°"
                )
                self.powermeter.log_summary("closed loop, signal too low")
                self.failed.emit("Powermeter signal too low")
                return

            if self._B_target is None:
                self._B_target = self.calibration.fit_poly_b(angle)

            B_target = self._B_target
            error = B_target - B_measured

            # emit progress BEFORE correction
            self.progress.emit(i + 1, angle, B_target, B_measured)

            self.log.info(
                f"Closed loop iteration {i + 1}/{self.max_iter} | "
                f"angle={angle:.2f}° | B target={B_target * 1e6:.3f} uW | "
                f"B measured={B_measured * 1e6:.3f} uW | "
                f"error={error / B_target * 100:+.2f} %"
            )

            if abs(error) < self.tol * B_target:
                self.log.info(f"Closed loop converged | angle={angle:.2f}°")
                self.powermeter.log_summary("closed loop, converged")
                self.finished.emit(angle)
                return

            new_angle = self.calibration.refine_angle_with_feedback(
                angle, B_target, B_measured
            )
            new_angle = float(np.clip(new_angle, 0, 45))

            self.log.info(
                f"Closed loop correction | {angle:.2f}° -> {new_angle:.2f}°"
            )

            self.polarizer.move_to(new_angle)
            angle = new_angle

        self.log.warning(
            f"Closed loop stopped after {self.max_iter} iterations "
            f"without reaching tolerance | angle={angle:.2f}°"
        )
        self.powermeter.log_summary("closed loop, iteration limit reached")
        self.finished.emit(angle)