from PyQt5 import QtWidgets, QtCore


class StatusBarManager(QtCore.QObject):
    """
    Segmented status bar with hardware connection indicators.

    Layout:
    [ PM ● | Stage ● ] [ λ ]        [ Power ]
    Temporary colored message overlays everything.
    """

    COLOR_CONNECTED = "#4CAF50"         # green
    COLOR_DISCONNECTED = "#F44336"      # red
    COLOR_UNKNOWN = "#9E9E9E"           # gray

    MSG_SUCCESS = "#4CAF50"
    MSG_WARNING = "#FF9800"
    MSG_ERROR = "#F44336"
    MSG_DEFAULT = "#E0E0E0"

    def __init__(self, statusbar: QtWidgets.QStatusBar, parent=None):
        super().__init__(parent)

        self.statusbar = statusbar

        # ============================================================
        # Hardware indicators (LEFT)
        # ============================================================
        self.hw_widget = QtWidgets.QWidget()
        self.hw_layout = QtWidgets.QHBoxLayout(self.hw_widget)
        self.hw_layout.setContentsMargins(0, 0, 0, 0)
        self.hw_layout.setSpacing(8)

        self.hw_separator = QtWidgets.QLabel("| ")
        self.hw_layout.addWidget(self.hw_separator)

        self.devices = {
            "PM": self._create_indicator("PM"),
            "Stage": self._create_indicator("Stage"),
        }

        for w in self.devices.values():
            self.hw_layout.addWidget(w)

        self.statusbar.addPermanentWidget(self.hw_widget)

        # ============================================================
        # EXPANDING SPACER  → pushes everything right
        # ============================================================
        self._spacer = QtWidgets.QWidget()
        self._spacer.setSizePolicy(
            QtWidgets.QSizePolicy.Expanding,
            QtWidgets.QSizePolicy.Preferred
        )
        self.statusbar.addPermanentWidget(self._spacer)
        
        # ============================================================
        # Measurement fields (RIGHT)
        # ============================================================
        self.sb_wavelength = QtWidgets.QLabel("|  λ: —")
        self.sb_power = QtWidgets.QLabel("|  Power: —")

        self.sb_wavelength.setMinimumWidth(65)
        self.sb_power.setMinimumWidth(100)

        self.statusbar.addPermanentWidget(self.sb_wavelength)
        self.statusbar.addPermanentWidget(self.sb_power)

        # ============================================================
        # Colored temporary message label (overlay)
        # ============================================================
        self.msg_label = QtWidgets.QLabel("")
        self.msg_label.setStyleSheet("padding-left: 10px;")
        self.statusbar.addWidget(self.msg_label, 1)

        # Timer
        self._clear_timer = QtCore.QTimer()
        self._clear_timer.setSingleShot(True)
        self._clear_timer.timeout.connect(self.clear_temp_message)

    # ------------------------------------------------------------------
    # Indicator creation
    # ------------------------------------------------------------------
    def _create_indicator(self, name: str) -> QtWidgets.QLabel:
        label = QtWidgets.QLabel(f"{name} ●")
        label.setStyleSheet(f"color: {self.COLOR_UNKNOWN};")
        return label

    # ------------------------------------------------------------------
    # Hardware state updates
    # ------------------------------------------------------------------
    def set_device_connected(self, name: str, connected: bool | None):

        if name not in self.devices:
            raise KeyError(f"Unknown device '{name}'")

        if connected is True:
            color = self.COLOR_CONNECTED
        elif connected is False:
            color = self.COLOR_DISCONNECTED
        else:
            color = self.COLOR_UNKNOWN

        self.devices[name].setStyleSheet(f"color: {color};")

    def pm_connected(self, state: bool):
        self.set_device_connected("PM", state)

    def stage_connected(self, state: bool):
        self.set_device_connected("Stage", state)

    # ------------------------------------------------------------------
    # Persistent measurement fields
    # ------------------------------------------------------------------
    def set_wavelength(self, value_nm: float | str):
        self.sb_wavelength.setText(f"|  λ: {value_nm} nm")

    def set_power(self, value_mw: float | str):
        if value_mw is None:
            self.sb_power.setText("|  Power: n.a.")
        else:
            self.sb_power.setText(f"|  Power: {value_mw:.1f} mW")

    # ------------------------------------------------------------------
    # Temporary colored messages
    # ------------------------------------------------------------------
    def _set_msg_style(self, color: str):
        self.msg_label.setStyleSheet(
            f"color: {color}; padding-left: 10px;"
        )

    def _start_timer(self, timeout_ms: int):
        if self._clear_timer.isActive():
            self._clear_timer.stop()
        self._clear_timer.start(timeout_ms)

    def show_message(self, text: str, timeout_ms: int = 4000):
        self._set_msg_style(self.MSG_DEFAULT)
        self.msg_label.setText(text)
        self._start_timer(timeout_ms)

    def show_success(self, text="Done", timeout_ms=3000):
        self._set_msg_style(self.MSG_SUCCESS)
        self.msg_label.setText(f"✓ {text}")
        self._start_timer(timeout_ms)

    def show_warning(self, text="Warning", timeout_ms=5000):
        self._set_msg_style(self.MSG_WARNING)
        self.msg_label.setText(f"⚠ {text}")
        self._start_timer(timeout_ms)

    def show_error(self, text="Error", timeout_ms=6000):
        self._set_msg_style(self.MSG_ERROR)
        self.msg_label.setText(f"✗ {text}")
        self._start_timer(timeout_ms)

    def clear_temp_message(self):
        self.msg_label.setText("")
