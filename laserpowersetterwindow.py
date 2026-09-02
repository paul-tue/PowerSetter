from pathlib import Path
from PyQt5 import QtWidgets, QtCore, QtGui
import numpy as np
import logging
from datetime import datetime
import os

from gui import Ui_MainWindow
from calibration import PolarizerCalibration
from closed_loop_controller import ClosedLoopController
from closed_loop_dialog import ClosedLoopDialog
from polarizer import Polarizer
from newport import Newport_2936R, CommandError
from calibration_dialog import CalibrationDialog
from calibration_worker import CalibrationWorker
from logger import PowerControlLogger
from statusbar import StatusBarManager

CALIBRATION_DIR = "./calibration_files/"

class LaserPowerSetterWindow(QtWidgets.QMainWindow):
    """
    Wrapper / controller for Ui_MainWindow.
    All application logic lives here.
    """

    VALID_WAVELENGTHS = [710, 730, 760, 860, 900, 920]
    MODE_IN_VIVO = "in-vivo"
    MODE_EX_VIVO = "ex-vivo"

    def __init__(self, parent=None):
        super().__init__(parent)
        # stage position member variable
        self.stage_angle = 0.0

        # create log file and add first entry
        self.log = PowerControlLogger()
        self.log.info(f"Application started")
        
        # member for setting in-vivo or ex-vivo
        self.setup_mode = None
        
        # start main UI
        self.ui = Ui_MainWindow()
        self.ui.setupUi(self)
        self.raise_()
        self.activateWindow()
        self._center_on_cursor_screen()

        # statusbar manager
        self.status_mgr = StatusBarManager(self.statusBar())

        # Hardware handles (can be None)
        self.polarizer, self.powermeter = self._init_hardware()

        # Internal state
        self.selected_wavelength = None
        self.calibration_timestamp = None

        # ask for in-vivo or ex-vivo mode
        QtCore.QTimer.singleShot(0, self._ask_setup_mode)

    # ------------------------------------------------------------------
    # Choose setup mode dialog
    # ------------------------------------------------------------------
    def _ask_setup_mode(self):
        msg = QtWidgets.QMessageBox(self)
        msg.setWindowTitle("Select setup mode")
        msg.setText("Which calibration mode do you want to use?")
        msg.setIcon(QtWidgets.QMessageBox.Question)

        in_vivo_btn = msg.addButton("In-vivo", QtWidgets.QMessageBox.AcceptRole)
        ex_vivo_btn = msg.addButton("Ex-vivo", QtWidgets.QMessageBox.AcceptRole)

        msg.setWindowModality(QtCore.Qt.ApplicationModal)
        msg.exec()

        if msg.clickedButton() == in_vivo_btn:
            self.setup_mode = self.MODE_IN_VIVO
        elif msg.clickedButton() == ex_vivo_btn:
            self.setup_mode = self.MODE_EX_VIVO
        self.log.info(f"Selected mode: {self.setup_mode}")
        self.setWindowTitle(f"PowerControl — {self.setup_mode}")

        self._init_after_setup_mode()

    # ------------------------------------------------------------------
    # Continue init after user has selected a setup
    # ------------------------------------------------------------------
    def _init_after_setup_mode(self):
         # GUI connections
        self._setup_ui_state()
        self._connect_signals()
        self._configure_power_widgets()

        # Calibration & closed loop handling
        self.calibration = PolarizerCalibration(mode=self.setup_mode)
        self.closed_loop = None
        self._closed_loop_enabled = False   # master switch
        self._correction_iterations = 0
        self._max_corrections = 3

    # ------------------------------------------------------------------
    # Hardware setup
    # ------------------------------------------------------------------
    def _init_hardware(self):
        try:
            polarizer = Polarizer()
            self.status_mgr.stage_connected(True)
            self.status_mgr.show_success("Stage connected")
            self.log.info(f"Rotational stage succesfully connected")
        except ConnectionError as e:
            self._error(
                        f"<b>Could not connect to the rotational stage!</b><br>"
                        f"Error code: {e} <br><br>"
                        f"Please check:<br>"
                        f"&bull; Controller hub on top of the setup is powered on<br>"
                        f"&bull; USB connection to the Thorlabs Controller hub<br>"
                        f"&bull; Rotational stage is not used by other software<br><br>"
                        f"Restart the application to let hardware changes take effect.<br><br>"
                        f"<i>The application will now continue in a simulation mode.</i>"
                        )
            self.log.warning(f"Rotational stage could not be connected, skipping powermeter initialization")
            self.status_mgr.stage_connected(False)
            self.status_mgr.set_device_connected("PM", None)
            return None, None
        try:
            powermeter = Newport_2936R()
            self.log.info(f"Powermeter succesfully connected: {powermeter.model_number}")
            self.log.info(
                f"Powermeter device id: {powermeter.device_id} | "
                f"serial number: {powermeter.serial_number}"
            )
            try:
                # firmware revision, useful when comparing working and failing setups
                self.log.info(f"Powermeter identification: {powermeter.ask('*IDN?')}")
            except Exception as e:
                self.log.warning(f"Powermeter did not answer *IDN?: {e}")
            self.status_mgr.pm_connected(True)
            self.status_mgr.show_success("Powermeter connected")
        except (ConnectionError, OSError, CommandError) as e:
            self.status_mgr.pm_connected(False)
            self.log.warning(f"Powermeter could not be connected: {e}")
            powermeter = None
        return polarizer, powermeter

    # ------------------------------------------------------------------
    # UI setup
    # ------------------------------------------------------------------
    def _setup_ui_state(self):
        """Initial UI state: locked until calibration is loaded."""
        self._set_power_controls_enabled(False)
        self._set_manual_move_enabled(False)

        # Power range: 0.5 – 50 mW
        self.ui.power_spinbox.setDecimals(2)
        self.ui.power_spinbox.setRange(0.5, 50.0)
        self.ui.power_spinbox.setSingleStep(0.1)

        self.ui.powerSlider.setRange(5, 500)  # scaled by 10
        self.ui.powerSlider.setValue(50)

        # init lcd number with current polarizer position
        if self.polarizer:
            current_pos = self.polarizer.get_position()
            self._update_lcd_number(current_pos)
        else:
            self._update_lcd_number(None)

        self.ui.closed_loop_checkbox.setChecked(False)
        self._closed_loop_enabled = False

        # Disable calibration if powermeter missing
        #if self.powermeter is None:
        #    self.ui.start_calibration_button.setEnabled(False)

    def _connect_signals(self):
        # Wavelength selection
        mapping = {
            self.ui.radioButton_710: 710,
            self.ui.radioButton_730: 730,
            self.ui.radioButton_760: 760,
            self.ui.radioButton_860: 860,
            self.ui.radioButton_900: 900,
            self.ui.radioButton_920: 920,
        }

        for btn, wl in mapping.items():
            btn.toggled.connect(lambda checked, w=wl: checked and self.load_calibration(w))
        
        # Power control
        self.ui.apply_power_button.clicked.connect(self.apply_power)
        self.ui.closed_loop_checkbox.toggled.connect(self._on_closed_loop_toggled)

        # Manual polarizer movement
        self.ui.pushButton_1.clicked.connect(lambda: self._move_polarizer_manually(+1.0))
        self.ui.pushButton_2.clicked.connect(lambda: self._move_polarizer_manually(+0.5))
        self.ui.pushButton_3.clicked.connect(lambda: self._move_polarizer_manually(+0.1))
        self.ui.pushButton_4.clicked.connect(lambda: self._move_polarizer_manually(-1.0))
        self.ui.pushButton_5.clicked.connect(lambda: self._move_polarizer_manually(-0.5))
        self.ui.pushButton_6.clicked.connect(lambda: self._move_polarizer_manually(-0.1))

        # New calibration
        self.ui.start_calibration_button.clicked.connect(self.start_calibration)

    def _configure_power_widgets(self):
        # Define ranges
        self.ui.powerSlider.setRange(5, 500)        # integer
        self.ui.power_spinbox.setRange(0.5, 50.0)   # mW
        self.ui.power_spinbox.setDecimals(2)
        self.ui.power_spinbox.setSingleStep(0.1)

        # Initial value
        self.ui.powerSlider.setValue(50)             # = 5.0 mW
        self.ui.power_spinbox.setValue(5.0)

        # Correct signal connections
        self.ui.powerSlider.valueChanged.connect(self._slider_to_spinbox)
        self.ui.power_spinbox.valueChanged.connect(self._spinbox_to_slider)

        # tooltip
        self.ui.closed_loop_checkbox.setToolTip("Requires powermeter (Channel B) to be connected")

    def _slider_to_spinbox(self, value: int):
        # slider: 5–500  →  spinbox: 0.5–50.0 mW
        power_mw = value / 10.0

        self.ui.power_spinbox.blockSignals(True)
        self.ui.power_spinbox.setValue(power_mw)
        self.ui.power_spinbox.blockSignals(False)

    def _spinbox_to_slider(self, value: float):
        slider_value = int(round(value * 10))

        self.ui.powerSlider.blockSignals(True)
        self.ui.powerSlider.setValue(slider_value)
        self.ui.powerSlider.blockSignals(False)

    def _on_closed_loop_toggled(self, checked: bool):
        if checked and self.powermeter is None:
            self._error(
                "<b>Closed-loop control requires a connected powermeter!</b><br><br>"
                "The system powermeter is not available, make sure the powermeter is turned on and is connected.<br>"
                "Hardware changes are taking effect after restart. Closed-loop mode will be disabled."
            )
            self.status_mgr.show_warning("Closed loop unavailable (no powermeter)")

            # revert checkbox without triggering signal again
            self.ui.closed_loop_checkbox.blockSignals(True)
            self.ui.closed_loop_checkbox.setChecked(False)
            self.ui.closed_loop_checkbox.blockSignals(False)

            self._closed_loop_enabled = False
            return

        self._closed_loop_enabled = checked

        if checked:
            self.status_mgr.show_success("Closed loop enabled")
            self.log.info("Closed loop enabled")
        else:
            self.status_mgr.show_message("Closed loop disabled")
            self.log.info("Closed loop disabled")

    # -----------------------------
    # Plot display
    # -----------------------------
    def _load_plot_image(self):
        # path to saved calibration plot
        plot_path = Path(CALIBRATION_DIR) / f"calibration_plot_{self.selected_wavelength}_{self.setup_mode}.png"

        if not plot_path.exists():
            print(f"Plot image not found: {plot_path}")
            return

        pixmap = QtGui.QPixmap(str(plot_path))

        # optional: scale to desired resolution / width
        target_width = 800  # for example, pixels
        pixmap = pixmap.scaledToWidth(target_width, QtCore.Qt.SmoothTransformation)

        # set the pixmap to the label
        self.ui.polarizer_plot_label.setPixmap(pixmap)

    def _update_lcd_number(self, angle=None):
        if angle is None:
            self.ui.polarizer_position_lcd.display("---")
        else:
            self.ui.polarizer_position_lcd.display(f"{angle:.2f}")

    # ------------------------------------------------------------------
    # Calibration loading
    # ------------------------------------------------------------------
    def load_calibration(self, wavelength):
        if wavelength not in self.VALID_WAVELENGTHS:
            return
        self.selected_wavelength = wavelength
        self.status_mgr.set_wavelength(self.selected_wavelength)
        try:
            _, (date, time) = self.calibration.load(self.selected_wavelength)
        except FileNotFoundError:
            self._error(f"<b>No calibration file found for wavelength {self.selected_wavelength} nm in {self.setup_mode} mode<b><br>"
                        f"Please do a calibration using this application")
            self.log.error(f"No calibration file | {self.selected_wavelength} nm | {self.setup_mode}")
            return
        
        self._set_power_controls_enabled(True)
        self._set_manual_move_enabled(True)

        self.status_mgr.show_success("Calibration loaded")
        self.status_mgr.set_power(None)

        self.log.info(
            f"Calibration loaded | "
            f"Wavelength: {self.selected_wavelength} nm | "
            f"Mode: {self.setup_mode} | "
            f"Date: {date} {time}"
        )

        info_string = (
            f"<b>Calibration file succesfully loaded!</b><br><br>"
            f"Wavelength: {self.selected_wavelength} nm<br>"
            f"Calibration date: {date}, {time}<br>"
            f"Setup: {self.setup_mode}"
        )
        today = datetime.now().date()
        age_days = (today - date).days
        if age_days > 10:
            info_string += f"<br><br><b>Calibration is older than 10 days!</b>"
            self.log.warning("Using calibration older than 10 days")
            self.status_mgr.show_warning("Old calibration file!")
        self._info(info_string)

        if self.powermeter != None:
            self.log.info(f"Setting powermeter wavelength to {self.selected_wavelength} nm")
            self.status_mgr.show_message("Set PM wavelength")
            self.powermeter.set_wavelength(self.selected_wavelength)

        self.calibration.export_plot()
        self._load_plot_image()

    # ------------------------------------------------------------------
    # Power control
    # ------------------------------------------------------------------
    def apply_power(self):
        p_target = self.ui.power_spinbox.value()*1e-3 # p_target = Watt!
        try:
            angle = self.calibration.angle_for_power(p_target)
            #self.status_mgr.set_power(p_target*1e3)
            self.log.info(
                f"Power request | {p_target*1e3:.2f} mW | {self.selected_wavelength} nm | Mode: {self.setup_mode} | Closed loop: {self._closed_loop_enabled}")
            self.status_mgr.show_message(f"Power request: {p_target*1e3:.2f} mW", timeout_ms=1000)
        except ValueError:
            self.status_mgr.show_error("Outside calibrated range!")
            self._error(f"Calibration file does not cover {p_target*1e3} mW!")
            self.log.warning(f"Power request | {p_target*1e3:.2f} mW | outside of calibrated power range")
            return
        if self.polarizer is None:
            self._info("No rotational stage is connected, so this angle can not be set by this software.<br><br>"
                       f"Calculated angle of the λ/2-plate: <b>{angle:.2f}°</b>")
            self.status_mgr.show_warning("No stage connected")
            self._update_lcd_number(None)
            self.calibration.export_plot(angle_est=angle, P_target=p_target)
            self._load_plot_image()
        else:
            try:
                self.polarizer.move_to(angle)
            except Exception: # TODO 
                self._error(
                    f"No connection to Thorlabs rotational stage! </br></br>" \
                    f"Make sure:<br>"
                    f"&bull; Controller hub on top of the setup is powered on<br>"
                    f"&bull; USB connection to the Thorlabs Controller hub is established<br>"
                    f"&bull; Rotational stage is not used by other software<br><br>"
                    f"Restart the application to let hardware changes take effect.<br><br>")
                self.status_mgr.stage_connected(False)
                self.status_mgr.show_error("Stage disconnected")
            self._pending_power = p_target
            self._correction_iterations = 0   # reset loop
            self._wait_for_stage_settle(angle)

    # ------------------------------------------------------------------
    # Manual polarizer movement
    # ------------------------------------------------------------------
    def _move_polarizer_manually(self, delta_deg):
        self.status_mgr.set_power(value_mw=None)
        if self.polarizer is None:
            self.ui.polarizer_position_lcd.display(f"{delta_deg:.2f}")
            self.log.warning("Manual move requested without rotational stage connected")
            self.status_mgr.show_warning("Rotational stage is not connected!")
            return
        current = self.polarizer.get_position()
        target = current + delta_deg
        self.polarizer.move_by(delta_deg)
        self.log.info(f"Manual move | angle={delta_deg:.2f}°")
        self._pending_power = None   # if no power target
        self._wait_for_stage_settle(target)
        self.status_mgr.show_message(f"Manually moving λ/2-plate by {delta_deg}°")

    # ------------------------------------------------------------------
    # New calibration
    # ------------------------------------------------------------------
    def start_calibration(self):
        if self.powermeter is None or self.polarizer is None:
            self._error(
                "<b>Calibration requires rotational stage and powermeter!</b><br><br>"
                "Restart the application to let hardware changes take effect."
            )
            return
        self.log.info(
            f"Started new calibration |"
            f"Wavelength: {self.selected_wavelength} nm | "
            )
        rotate_steps = np.arange(0, 48, 3)
        self.polarizer.move_to(0)
        dialog = CalibrationDialog(self, total_steps=len(rotate_steps))

        thread = QtCore.QThread(self)
        worker = CalibrationWorker(
            calibration=self.calibration,
            wavelength=self.selected_wavelength,
            polarizer=self.polarizer,
            powermeter=self.powermeter
        )

        worker.moveToThread(thread)

        # ---- Connections ----
        dialog.button.clicked.connect(thread.start)
        dialog.button.clicked.connect(
            lambda: self._on_calibration_started(dialog, thread, worker)
        )

        thread.started.connect(worker.run)

        worker.progress.connect(
            lambda i, total, angle: self._update_calibration_progress(
                dialog, i, total, angle
            )
        )

        worker.finished.connect(
            lambda filename: self._calibration_finished(
                dialog, filename, thread
            )
        )

        worker.error.connect(
            lambda msg: self._calibration_error(
                dialog, msg, thread
            )
        )

        worker.cancelled.connect(
            lambda: self._calibration_cancelled(
                dialog, thread)
        )

        worker.finished.connect(thread.quit)
        worker.finished.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)

        dialog.exec()

    # ------------------------------------------------------------------
    # Application close handling
    # ------------------------------------------------------------------
    def closeEvent(self, event):
        answer = QtWidgets.QMessageBox.question(
            self,
            "Quit",
            "Do you want to quit the application?",
            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
            QtWidgets.QMessageBox.No
        )

        if answer != QtWidgets.QMessageBox.Yes:
            self.log.info("Quitting cancelled by user")
            event.ignore()
            return

        self.log.info("Application closed by user")
        self._shutdown_hardware()
        logging.shutdown()
        event.accept()

    def _shutdown_hardware(self):
        """
        Closes both instruments, each independently of the other.

        They used to share one try block, so the powermeter raising on the way
        out meant the rotational stage was never closed at all. Both close
        methods do nothing if the connection is already closed, so the atexit
        hooks that run afterwards do not close anything a second time.
        """
        for name, device, close_method in (
                ("powermeter", self.powermeter, "close_device"),
                ("rotational stage", self.polarizer, "close")):

            if device is None:
                continue

            try:
                getattr(device, close_method)()
                self.log.info(f"Closed the connection to the {name}")
            except Exception as e:
                self.log.warning(f"Error while closing the {name}: {e}")
                self._error(
                    f"<b>Could not close the {name} properly:</b><br>{e}<br><br>"
                    f"<i>If the next start cannot find the device, "
                    f"unplug and reconnect it.</i>"
                )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _wait_for_stage_settle(self, target, tol=0.05, stable_cycles=3):
        "Rotational stage tends to stop moving before the position is reached"
        "or sometimes overshoots"
        self._stable_counter = 0

        def poll():
            pos = self.polarizer.get_position()
            if abs(pos - target) < tol:
                self._stable_counter += 1
            else:
                self._stable_counter = 0
            if self._stable_counter >= stable_cycles:
                self._after_stage_move(target, self._pending_power)
            else:
                QtCore.QTimer.singleShot(10, poll)

        poll()

    def _after_stage_move(self, angle, p_target):
        if self.calibration.calibration_data is None:
            return
        self.calibration.export_plot(angle_est=angle, P_target=p_target)
        self._load_plot_image()
        # move manually does not require power updates
        if p_target:
            self.status_mgr.set_power(p_target*1e3)
        self._update_lcd_number(angle)
        if (self.powermeter is None or not self._closed_loop_enabled or p_target is None):
            self.status_mgr.show_success(f"Stage moved to {angle:.2f}°")
            self.log.info(f"Stage moved | angle={angle:.2f}°")
            return
        
        # Closed Loop is starting!

        self.status_mgr.show_message("Starting closed loop", timeout_ms=1500)

        dialog = ClosedLoopDialog(self, max_iter=3)

        thread = QtCore.QThread(self)
        self.closed_loop = ClosedLoopController(
            polarizer=self.polarizer,
            powermeter=self.powermeter,
            calibration=self.calibration
        )

        self.closed_loop.configure(angle, self.selected_wavelength)
        self.closed_loop.moveToThread(thread)

        # -----------------------------
        # Connections
        # -----------------------------
        # run must be the bound method of the moved object. Connecting a lambda
        # here would run the loop in the thread that made the connection, which
        # is the GUI thread, and the dialog would stay unpainted until the loop
        # gave the event loop a chance to run.
        thread.started.connect(self.closed_loop.run)

        self.closed_loop.progress.connect(
            lambda i, ang, Bt, Bm: self._update_closed_loop(dialog, i, ang, Bt, Bm)
        )

        self.closed_loop.finished.connect(
            lambda ang: self._closed_loop_finished(dialog, ang, thread)
        )

        self.closed_loop.failed.connect(
            lambda msg: self._closed_loop_failed(dialog, msg, thread)
        )

        self.closed_loop.aborted.connect(
            lambda ang: self._closed_loop_aborted(dialog, ang, thread)
        )

        dialog.abort_button.clicked.connect(
            lambda: self._request_closed_loop_abort(dialog)
        )

        for signal in (self.closed_loop.finished,
                       self.closed_loop.failed,
                       self.closed_loop.aborted):
            signal.connect(thread.quit)
        self.closed_loop.finished.connect(self.closed_loop.deleteLater)
        thread.finished.connect(thread.deleteLater)

        # -----------------------------
        # Start
        # -----------------------------
        thread.start()
        dialog.exec()
       

    def _center_on_cursor_screen(self):
        screen = QtWidgets.QApplication.screenAt(QtGui.QCursor.pos())
        if screen is None:
            screen = QtWidgets.QApplication.primaryScreen()

        screen_geometry = screen.availableGeometry()
        window_geometry = self.frameGeometry()
        window_geometry.moveCenter(screen_geometry.center())

        self.move(window_geometry.topLeft())

    def _set_power_controls_enabled(self, enabled: bool):
        self.ui.powerSlider.setEnabled(enabled)
        self.ui.power_spinbox.setEnabled(enabled)
        self.ui.apply_power_button.setEnabled(enabled)

    def _set_manual_move_enabled(self, enabled: bool):
        for btn in (
            self.ui.pushButton_1,
            self.ui.pushButton_2,
            self.ui.pushButton_3,
            self.ui.pushButton_4,
            self.ui.pushButton_5,
            self.ui.pushButton_6,
        ):
            btn.setEnabled(enabled)

    def _info(self, text):
        msg = QtWidgets.QMessageBox(self)
        msg.setIcon(QtWidgets.QMessageBox.Information)
        msg.setWindowTitle("Information")
        msg.setTextFormat(QtCore.Qt.RichText)
        msg.setText(text)
        msg.exec_()

    def _error(self, text):
        msg = QtWidgets.QMessageBox(self)
        msg.setIcon(QtWidgets.QMessageBox.Critical)
        msg.setWindowTitle("Error")
        msg.setTextFormat(QtCore.Qt.RichText)
        msg.setText(text)
        msg.exec_()

    def _on_calibration_started(self, dialog, thread, worker):
        dialog.button.setText("Cancel")
        dialog.button.setEnabled(True)

        dialog.button.clicked.disconnect()
        dialog.button.clicked.connect(worker.cancel)   # add cancel support

    def _update_calibration_progress(self, dialog, step, total, angle):
        dialog.progress.setValue(step)
        dialog.text.setText(
            f"<i>Calibrating...</i><br><br>"
            f"λ/2-plate position: {angle:.1f}°<br>"
            f"Step {step} of {total}"
        )
        self._update_lcd_number(angle)
        QtWidgets.QApplication.processEvents()

    def _calibration_finished(self, dialog, filename, thread):
        dialog.text.setText(
            "Calibration finished successfully.\n\n"
            "The calibration file gets loaded automatically."
        )
        dialog.button.setText("Finish")
        dialog.button.setEnabled(True)
        dialog.button.clicked.disconnect()
        dialog.button.clicked.connect(dialog.accept)
        self.status_mgr.show_success("Calibration done")
        self.log.info("Calibration succesfully finished")
        self.load_calibration(self.selected_wavelength)

    def _calibration_error(self, dialog, message, thread):
        QtWidgets.QMessageBox.critical(dialog, "Calibration error", message)
        self.log.error(f"Error occured during calibration: {message}")
        self.status_mgr.show_error("Calibration error")
        dialog.reject()

    def _calibration_cancelled(self, dialog, thread):
        dialog.text.setText(
            "<b>Calibration cancelled.</b><br><br>"
            "No calibration file was saved."
        )
        self.log.warning("User cancelled calibration procedure")
        dialog.button.setText("Close")
        dialog.button.clicked.disconnect()
        dialog.button.clicked.connect(dialog.accept)
        self.status_mgr.show_warning("Calibration cancelled")

    def _update_closed_loop(self, dialog, i, angle, B_target, B_measured):
        dialog.progress.setValue(i)

        dialog.text.setText(
            f"<b>Closed loop iteration {i}</b><br>"
            f"Angle: {angle:.2f}°"
        )

        dialog.power_label.setText(
            f"B target: {B_target*1e6:.2f} µW\n"
            f"B measured: {B_measured*1e6:.2f} µW"
        )

    def _request_closed_loop_abort(self, dialog):
        """
        Abort button: stop the stage at once, then ask the loop to stop.

        The loop is inside a measurement that takes seconds, so it cannot react
        immediately. The stage is therefore stopped from here rather than by
        the loop, and the dialog stays open until the loop confirms.
        """
        self.log.warning("Closed loop abort requested by user")
        dialog.abort_button.setEnabled(False)
        dialog.text.setText(
            "<b>Aborting...</b><br>Stage stopped, waiting for the "
            "running measurement to finish."
        )

        try:
            self.polarizer.stop()
        except Exception as e:
            self.log.error(f"Could not stop the rotational stage: {e}")
            self._error(f"<b>Could not stop the rotational stage:</b><br>{e}")

        if self.closed_loop is not None:
            self.closed_loop.abort()

    def _closed_loop_aborted(self, dialog, angle, thread):
        self.status_mgr.show_warning("Closed loop aborted")
        self.log.warning(f"Closed loop aborted at angle {angle:.2f}°")
        self._update_lcd_number(angle)
        dialog.done(QtWidgets.QDialog.Rejected)

    def _closed_loop_finished(self, dialog, angle, thread):
        dialog.text.setText(
            f"<b>Closed loop stabilized</b><br><br>"
            f"Final angle: {angle:.2f}°"
        )

        dialog.progress.setValue(dialog.progress.maximum())

        self.status_mgr.show_success("Closed loop stabilized")
        self.log.info(f"Closed loop finished at angle {angle:.2f}°")

        dialog.accept()

    def _closed_loop_failed(self, dialog, message, thread):
        QtWidgets.QMessageBox.critical(dialog, "Closed-loop error", message)

        self.status_mgr.show_warning("Closed loop failed")
        self.log.warning(f"Closed loop failed: {message}")

        # done() and not reject(), which the dialog uses to request an abort
        dialog.done(QtWidgets.QDialog.Rejected)


def set_dark_mode():
    app.setStyle("Fusion")  # important for consistent palette behavior

    dark_palette = QtGui.QPalette()

    dark_palette.setColor(QtGui.QPalette.Window, QtGui.QColor(53, 53, 53))
    dark_palette.setColor(QtGui.QPalette.WindowText, QtCore.Qt.white)
    dark_palette.setColor(QtGui.QPalette.Base, QtGui.QColor(35, 35, 35))
    dark_palette.setColor(QtGui.QPalette.AlternateBase, QtGui.QColor(53, 53, 53))
    dark_palette.setColor(QtGui.QPalette.ToolTipBase, QtCore.Qt.white)
    dark_palette.setColor(QtGui.QPalette.ToolTipText, QtCore.Qt.white)
    dark_palette.setColor(QtGui.QPalette.Text, QtCore.Qt.white)
    dark_palette.setColor(QtGui.QPalette.Button, QtGui.QColor(53, 53, 53))
    dark_palette.setColor(QtGui.QPalette.ButtonText, QtCore.Qt.white)
    dark_palette.setColor(QtGui.QPalette.BrightText, QtCore.Qt.red)
    dark_palette.setColor(QtGui.QPalette.Highlight, QtGui.QColor(156, 16, 16))
    dark_palette.setColor(QtGui.QPalette.HighlightedText, QtCore.Qt.black)
    app.setPalette(dark_palette)

def resource_path(rel_path):
    base = getattr(sys, "_MEIPASS", os.path.dirname(__file__))
    return os.path.join(base, rel_path)

if __name__ == "__main__":
    import sys
    icon_path = resource_path("icon.ico")
    app = QtWidgets.QApplication(sys.argv)
    app.setWindowIcon(QtGui.QIcon(icon_path))
    set_dark_mode()
    win = LaserPowerSetterWindow()
    win.setWindowIcon(QtGui.QIcon(icon_path))
    win.show()
    sys.exit(app.exec_())