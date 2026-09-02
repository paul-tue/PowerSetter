from PyQt5 import QtCore
import logging
import traceback
import numpy as np

class ClosedLoopController(QtCore.QObject):
    finished = QtCore.pyqtSignal(float)
    failed = QtCore.pyqtSignal(str)
    aborted = QtCore.pyqtSignal(float)

    # iteration, angle, B_target, B_measured
    progress = QtCore.pyqtSignal(int, float, float, float)

    def __init__(self, polarizer, powermeter, calibration, parent=None):
        super().__init__(parent)

        self.polarizer = polarizer
        self.powermeter = powermeter
        self.calibration = calibration

        self.max_iter = 3
        self.tol = 0.005
        # largest angle change a single correction may make, see run()
        self.max_step_deg = 2.0
        self._B_target = None
        self._abort = False
        self.start_angle = 0.0
        self.wavelength = None
        self.log = logging.getLogger("PowerControl")

    def configure(self, start_angle, wavelength):
        """
        Sets what the next run() works on.

        run() takes no arguments so that it can be connected directly to
        QThread.started. Connecting a lambda there instead would run the loop
        in the thread that made the connection, which is the GUI thread.
        """
        self.start_angle = float(start_angle)
        self.wavelength = wavelength
        self._abort = False

    def abort(self):
        """
        Asks the loop to stop. Called from the GUI thread, so it only sets a
        flag; the loop checks it between steps. Stopping the stage is done by
        the caller, which must not wait for the loop to notice.
        """
        self._abort = True

    def _abort_requested(self, angle) -> bool:
        if not self._abort:
            return False
        self.log.warning(f"Closed loop aborted by user | angle={angle:.2f}°")
        self.powermeter.log_summary(f"closed loop aborted at {angle:.2f}deg")
        self.aborted.emit(angle)
        return True

    def run(self):
        angle = self.start_angle
        wavelength = self.wavelength
        self._B_target = None

        self.log.info(
            f"Closed loop started | start angle={angle:.2f}° | {wavelength} nm"
        )
        self.powermeter.reset_stats()

        for i in range(self.max_iter):

            if self._abort_requested(angle):
                return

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

            # a read takes seconds, so check again before acting on it
            if self._abort_requested(angle):
                return

            if self._B_target is None:
                self._B_target = self.calibration.fit_poly_b(angle)

            B_target = self._B_target
            error = B_target - B_measured

            # A reading far below target means the beam is blocked or the
            # sensor sees nothing. Correcting for it would drive the waveplate
            # towards zero degrees, which is maximum power, so stop instead.
            if B_measured < 0.5 * B_target:
                self.log.warning(
                    f"Closed loop aborted | signal too low | "
                    f"B measured={B_measured * 1e6:.3f} uW against a target of "
                    f"{B_target * 1e6:.3f} uW at {angle:.2f}°"
                )
                self.powermeter.log_summary("closed loop, signal too low")
                self.failed.emit(
                    "Powermeter signal too low! Make sure powermeter B receives light")
                return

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

            proposed = self.calibration.refine_angle_with_feedback(
                angle, B_target, B_measured
            )
            step = proposed - angle

            # A correction that is not a number would pass every comparison
            # below and reach the stage as a target position, so it is caught
            # here rather than clamped.
            if not np.isfinite(step):
                self.log.error(
                    f"Closed loop aborted | correction is not a number | "
                    f"angle={angle:.2f}° | B target={B_target * 1e6:.3f} uW | "
                    f"B measured={B_measured * 1e6:.3f} uW"
                )
                self.powermeter.log_summary("closed loop, invalid correction")
                self.failed.emit("Closed loop could not compute a correction")
                return

            # No single correction may move the waveplate far. The check above
            # bounds how wrong a reading may be, not how far acting on it moves
            # the stage, and the correction points towards zero degrees, which
            # is maximum power. Real corrections are hundredths of a degree.
            if abs(step) > self.max_step_deg:
                self.log.warning(
                    f"Closed loop correction of {step:+.2f}° exceeds the "
                    f"{self.max_step_deg:.1f}° limit and was clamped | "
                    f"angle={angle:.2f}°"
                )
                step = float(np.clip(step, -self.max_step_deg, self.max_step_deg))

            new_angle = float(np.clip(angle + step, 0, 45))

            self.log.info(
                f"Closed loop correction | {angle:.2f}° -> {new_angle:.2f}°"
            )

            # last check before touching the stage, an abort here has already
            # stopped it and moving again would undo that
            if self._abort_requested(angle):
                return

            self.polarizer.move_to(new_angle)
            angle = new_angle

        self.log.warning(
            f"Closed loop stopped after {self.max_iter} iterations "
            f"without reaching tolerance | angle={angle:.2f}°"
        )
        self.powermeter.log_summary("closed loop, iteration limit reached")
        self.finished.emit(angle)