from PyQt5 import QtCore, QtGui, QtWidgets


class Ui_MainWindow(object):

    def setupUi(self, MainWindow):

        # ==================================================
        # Main window setup
        # ==================================================
        MainWindow.setObjectName("MainWindow")
        #MainWindow.resize(560, 820)

        sizePolicy = QtWidgets.QSizePolicy(
            QtWidgets.QSizePolicy.Fixed,
            QtWidgets.QSizePolicy.Fixed
        )
        sizePolicy.setHorizontalStretch(0)
        sizePolicy.setVerticalStretch(0)
        sizePolicy.setHeightForWidth(
            MainWindow.sizePolicy().hasHeightForWidth()
        )
        MainWindow.setSizePolicy(sizePolicy)

        MainWindow.setMinimumSize(QtCore.QSize(560, 860))
        MainWindow.setMaximumSize(QtCore.QSize(560, 860))
        #MainWindow.setWindowTitle("PowerControl")
        MainWindow.setLocale(
            QtCore.QLocale(
                QtCore.QLocale.English,
                QtCore.QLocale.UnitedStates
            )
        )

        # ==================================================
        # Central widget and main layout
        # ==================================================
        self.centralwidget = QtWidgets.QWidget(MainWindow)
        self.centralwidget.setObjectName("centralwidget")

        self.layoutWidget = QtWidgets.QWidget(self.centralwidget)
        self.layoutWidget.setGeometry(QtCore.QRect(20, 0, 520, 820))
        self.layoutWidget.setObjectName("layoutWidget")

        self.verticalLayout = QtWidgets.QVBoxLayout(self.layoutWidget)
        self.verticalLayout.setContentsMargins(0, 0, 0, 0)
        self.verticalLayout.setSpacing(5)
        self.verticalLayout.setObjectName("verticalLayout")

        # ==================================================
        # Header
        # ==================================================
        spacerItem = QtWidgets.QSpacerItem(
            20, 10,
            QtWidgets.QSizePolicy.Minimum,
            QtWidgets.QSizePolicy.Fixed
        )
        self.verticalLayout.addItem(spacerItem)

        self.header_label = QtWidgets.QLabel(self.layoutWidget)
        font = QtGui.QFont()
        font.setPointSize(10)
        self.header_label.setFont(font)
        self.header_label.setTextFormat(QtCore.Qt.PlainText)
        self.header_label.setAlignment(QtCore.Qt.AlignCenter)
        self.header_label.setObjectName("header_label")
        self.verticalLayout.addWidget(self.header_label)

        spacerItem1 = QtWidgets.QSpacerItem(
            20, 10,
            QtWidgets.QSizePolicy.Minimum,
            QtWidgets.QSizePolicy.Fixed
        )
        self.verticalLayout.addItem(spacerItem1)

        # ==================================================
        # Wavelength selection (radio buttons)
        # ==================================================
        self.gridLayout = QtWidgets.QGridLayout()
        self.gridLayout.setObjectName("gridLayout")

        self.radioButton_710 = QtWidgets.QRadioButton(self.layoutWidget)
        font = QtGui.QFont()
        font.setPointSize(10)
        self.radioButton_710.setFont(font)
        self.radioButton_710.setObjectName("radioButton_710")
        self.gridLayout.addWidget(self.radioButton_710, 0, 0)

        self.radioButton_860 = QtWidgets.QRadioButton(self.layoutWidget)
        font = QtGui.QFont()
        font.setPointSize(10)
        self.radioButton_860.setFont(font)
        self.radioButton_860.setObjectName("radioButton_860")
        self.gridLayout.addWidget(self.radioButton_860, 0, 1)

        self.radioButton_730 = QtWidgets.QRadioButton(self.layoutWidget)
        font = QtGui.QFont()
        font.setPointSize(10)
        self.radioButton_730.setFont(font)
        self.radioButton_730.setObjectName("radioButton_730")
        self.gridLayout.addWidget(self.radioButton_730, 1, 0)

        self.radioButton_900 = QtWidgets.QRadioButton(self.layoutWidget)
        font = QtGui.QFont()
        font.setPointSize(10)
        self.radioButton_900.setFont(font)
        self.radioButton_900.setObjectName("radioButton_900")
        self.gridLayout.addWidget(self.radioButton_900, 1, 1)

        self.radioButton_760 = QtWidgets.QRadioButton(self.layoutWidget)
        font = QtGui.QFont()
        font.setPointSize(10)
        self.radioButton_760.setFont(font)
        self.radioButton_760.setObjectName("radioButton_760")
        self.gridLayout.addWidget(self.radioButton_760, 2, 0)

        self.radioButton_920 = QtWidgets.QRadioButton(self.layoutWidget)
        font = QtGui.QFont()
        font.setPointSize(10)
        self.radioButton_920.setFont(font)
        self.radioButton_920.setObjectName("radioButton_920")
        self.gridLayout.addWidget(self.radioButton_920, 2, 1)

        self.verticalLayout.addLayout(self.gridLayout)

        spacerItem3 = QtWidgets.QSpacerItem(
            20, 18,
            QtWidgets.QSizePolicy.Minimum,
            QtWidgets.QSizePolicy.Expanding
        )
        self.verticalLayout.addItem(spacerItem3)

        # ==================================================
        # Power selection
        # ==================================================
        self.line_4 = QtWidgets.QFrame(self.layoutWidget)
        self.line_4.setFrameShape(QtWidgets.QFrame.HLine)
        self.line_4.setFrameShadow(QtWidgets.QFrame.Sunken)
        self.line_4.setObjectName("line_4")
        self.verticalLayout.addWidget(self.line_4)

        spacerItem4 = QtWidgets.QSpacerItem(
            20, 18,
            QtWidgets.QSizePolicy.Minimum,
            QtWidgets.QSizePolicy.Expanding
        )
        self.verticalLayout.addItem(spacerItem4)

        self.select_power_label = QtWidgets.QLabel(self.layoutWidget)
        font = QtGui.QFont()
        font.setPointSize(10)
        self.select_power_label.setFont(font)
        self.select_power_label.setAlignment(
            QtCore.Qt.AlignLeading |
            QtCore.Qt.AlignLeft |
            QtCore.Qt.AlignVCenter
        )
        self.select_power_label.setObjectName("select_power_label")
        self.verticalLayout.addWidget(self.select_power_label)

        self.horizontalLayout = QtWidgets.QHBoxLayout()

        self.powerSlider = QtWidgets.QSlider(self.layoutWidget)
        self.powerSlider.setMinimum(5)
        self.powerSlider.setMaximum(500)
        self.powerSlider.setValue(30)
        self.powerSlider.setOrientation(QtCore.Qt.Horizontal)
        self.powerSlider.setTickPosition(QtWidgets.QSlider.TicksBothSides)
        self.powerSlider.setTickInterval(50)
        self.powerSlider.setObjectName("powerSlider")
        self.horizontalLayout.addWidget(self.powerSlider)

        self.power_spinbox = QtWidgets.QDoubleSpinBox(self.layoutWidget)
        font = QtGui.QFont()
        font.setPointSize(10)
        self.power_spinbox.setFont(font)
        self.power_spinbox.setObjectName("power_spinbox")
        self.horizontalLayout.addWidget(self.power_spinbox)

        spacerItem5 = QtWidgets.QSpacerItem(
            20, 20,
            QtWidgets.QSizePolicy.Fixed,
            QtWidgets.QSizePolicy.Minimum
        )
        self.horizontalLayout.addItem(spacerItem5)

        self.closed_loop_checkbox = QtWidgets.QCheckBox(self.layoutWidget)
        font = QtGui.QFont()
        font.setPointSize(10)
        self.closed_loop_checkbox.setFont(font)
        self.closed_loop_checkbox.setObjectName("closed_loop_checkbox")
        self.closed_loop_checkbox.setText("Closed loop")
        self.horizontalLayout.addWidget(self.closed_loop_checkbox)

        self.horizontalLayout.addItem(spacerItem5)

        self.apply_power_button = QtWidgets.QPushButton(self.layoutWidget)
        font = QtGui.QFont()
        font.setPointSize(11)
        font.setBold(True)
        self.apply_power_button.setFont(font)

        self.apply_power_button.setMinimumHeight(44)   # taller button
        self.apply_power_button.setMinimumWidth(140)

        self.apply_power_button.setStyleSheet("""
            QPushButton {
                border: 3px solid #9c1010;
                border-radius: 6px;
                background-color: #858585;
                padding: 6px 16px;
            }
            QPushButton:hover {
                background-color: #ffe5e5;   /* light red */
                border-color: #aa3333;
            }
            }
            QPushButton:pressed {
                background-color: #f0c0c0;
            }
        """)

        self.horizontalLayout.addWidget(self.apply_power_button)

        self.verticalLayout.addLayout(self.horizontalLayout)

        # ==================================================
        # Polarizer view
        # ==================================================
        self.polarizer_plot_label = QtWidgets.QLabel(self.layoutWidget)
        self.polarizer_plot_label.setAlignment(QtCore.Qt.AlignCenter)
        self.polarizer_plot_label.setMinimumHeight(300)  # adjust height
        self.polarizer_plot_label.setScaledContents(True)  # allow scaling
        self.verticalLayout.addWidget(self.polarizer_plot_label)

        spacerItem6 = QtWidgets.QSpacerItem(
            40, 40,
            QtWidgets.QSizePolicy.Minimum,
            QtWidgets.QSizePolicy.Expanding
        )
        self.verticalLayout.addItem(spacerItem6)

        # ==================================================
        # Current polarizer position display
        # ==================================================
        position_layout = QtWidgets.QHBoxLayout()

        position_label = QtWidgets.QLabel(self.layoutWidget)
        position_label.setText("Current λ/2-plate position: ")
        font = QtGui.QFont()
        font.setPointSize(10)
        position_label.setFont(font)

        self.polarizer_position_lcd = QtWidgets.QLCDNumber()
        self.polarizer_position_lcd.setDigitCount(5)
        self.polarizer_position_lcd.setSegmentStyle(QtWidgets.QLCDNumber.Flat)
        self.polarizer_position_lcd.setMinimumHeight(40)
        self.polarizer_position_lcd.setStyleSheet("""
        QLCDNumber {
            background-color: #111;
            color: #ff4040;
            border: 2px solid #666;
            border-radius: 6px;
            padding: 6px;
        }
        QLCDNumber::segment {
            background-color: transparent;
        }
        """)

        lcd_frame = QtWidgets.QFrame()
        lcd_frame.setStyleSheet("""
        QFrame {
            background-color: #2a2a2a;
            border: 1px solid #888;
            border-radius: 8px;
        }
        """)

        frame_layout = QtWidgets.QHBoxLayout(lcd_frame)
        frame_layout.setContentsMargins(6, 6, 6, 6)
        frame_layout.addWidget(self.polarizer_position_lcd)

        position_layout.addWidget(position_label)
        position_layout.addWidget(lcd_frame)
        position_layout.addStretch()

        self.verticalLayout.addLayout(position_layout)

        spacerItem = QtWidgets.QSpacerItem(
            40, 40,
            QtWidgets.QSizePolicy.Minimum,
            QtWidgets.QSizePolicy.Expanding
        )
        self.verticalLayout.addItem(spacerItem)


        # ==================================================
        # Manual polarizer movement
        # ==================================================
        self.manually_move_label = QtWidgets.QLabel(self.layoutWidget)
        font = QtGui.QFont()
        font.setPointSize(10)
        self.manually_move_label.setFont(font)
        self.manually_move_label.setObjectName("manually_move_label")
        self.verticalLayout.addWidget(self.manually_move_label)

        self.gridLayout_3 = QtWidgets.QGridLayout()

        self.pushButton_1 = QtWidgets.QPushButton(self.layoutWidget)
        self.gridLayout_3.addWidget(self.pushButton_1, 0, 0)

        self.pushButton_2 = QtWidgets.QPushButton(self.layoutWidget)
        self.gridLayout_3.addWidget(self.pushButton_2, 0, 1)

        self.pushButton_3 = QtWidgets.QPushButton(self.layoutWidget)
        self.gridLayout_3.addWidget(self.pushButton_3, 0, 2)

        self.pushButton_4 = QtWidgets.QPushButton(self.layoutWidget)
        self.gridLayout_3.addWidget(self.pushButton_4, 1, 0)

        self.pushButton_5 = QtWidgets.QPushButton(self.layoutWidget)
        self.gridLayout_3.addWidget(self.pushButton_5, 1, 1)

        self.pushButton_6 = QtWidgets.QPushButton(self.layoutWidget)
        self.gridLayout_3.addWidget(self.pushButton_6, 1, 2)

        self.verticalLayout.addLayout(self.gridLayout_3)

        spacerItem7 = QtWidgets.QSpacerItem(
            20, 25,
            QtWidgets.QSizePolicy.Minimum,
            QtWidgets.QSizePolicy.Expanding
        )
        self.verticalLayout.addItem(spacerItem7)

        # ==================================================
        # New calibration section
        # ==================================================
        self.line_3 = QtWidgets.QFrame(self.layoutWidget)
        self.line_3.setFrameShape(QtWidgets.QFrame.HLine)
        self.line_3.setFrameShadow(QtWidgets.QFrame.Sunken)
        self.line_3.setObjectName("line_3")
        self.verticalLayout.addWidget(self.line_3)

        spacerItem8 = QtWidgets.QSpacerItem(
            20, 18,
            QtWidgets.QSizePolicy.Minimum,
            QtWidgets.QSizePolicy.Expanding
        )
        self.verticalLayout.addItem(spacerItem8)

        self.new_calibration_label = QtWidgets.QLabel(self.layoutWidget)
        font = QtGui.QFont()
        font.setPointSize(10)
        self.new_calibration_label.setFont(font)
        self.new_calibration_label.setAlignment(
            QtCore.Qt.AlignLeading |
            QtCore.Qt.AlignLeft |
            QtCore.Qt.AlignVCenter
        )
        self.new_calibration_label.setObjectName("new_calibration_label")
        self.verticalLayout.addWidget(self.new_calibration_label)

        spacerItem9 = QtWidgets.QSpacerItem(
            20, 13,
            QtWidgets.QSizePolicy.Minimum,
            QtWidgets.QSizePolicy.Fixed
        )
        self.verticalLayout.addItem(spacerItem9)

        self.start_calibration_button = QtWidgets.QPushButton(self.layoutWidget)
        self.start_calibration_button.setMinimumSize(QtCore.QSize(0, 40))
        font = QtGui.QFont()
        font.setPointSize(10)
        font.setBold(True)
        self.start_calibration_button.setFont(font)
        self.start_calibration_button.setAutoRepeatDelay(1000)
        self.start_calibration_button.setAutoRepeatInterval(1000)
        self.start_calibration_button.setObjectName("start_calibration_button")
        self.verticalLayout.addWidget(self.start_calibration_button)

        # ==================================================
        # Status bar
        # ==================================================
        MainWindow.setCentralWidget(self.centralwidget)
        self.statusbar = QtWidgets.QStatusBar(MainWindow)
        self.statusbar.setStyleSheet(
                        """
                            QStatusBar {
                                border-top: 1px solid #808080;
                                padding-left: 5px;
                            }
                        """)
        self.statusbar.setSizeGripEnabled(True)
        self.statusbar.setObjectName("statusbar")
        MainWindow.setStatusBar(self.statusbar)

        # ==================================================
        # Translation and signal connections
        # ==================================================
        self.retranslateUi(MainWindow)

        QtCore.QMetaObject.connectSlotsByName(MainWindow)


    def retranslateUi(self, MainWindow):
        _translate = QtCore.QCoreApplication.translate

        self.header_label.setText(
            _translate(
                "MainWindow",
                "Select wavelength of MaiTai (and load corresponding calibration file)"
            )
        )
        self.radioButton_860.setText(_translate("MainWindow", "860"))
        self.radioButton_730.setText(_translate("MainWindow", "730"))
        self.radioButton_900.setText(_translate("MainWindow", "900"))
        self.radioButton_710.setText(_translate("MainWindow", "710"))
        self.radioButton_760.setText(_translate("MainWindow", "760"))
        self.radioButton_920.setText(_translate("MainWindow", "920"))
        self.select_power_label.setText(
            _translate("MainWindow", "Select desired output power [mW]")
        )
        self.apply_power_button.setText(_translate("MainWindow", "Apply"))

        self.manually_move_label.setText(
            _translate("MainWindow", "Manually rotate λ/2-plate")
        )
        self.pushButton_1.setText(_translate("MainWindow", "+1°"))
        self.pushButton_2.setText(_translate("MainWindow", "+0.5°"))
        self.pushButton_3.setText(_translate("MainWindow", "+0.1°"))
        self.pushButton_4.setText(_translate("MainWindow", "-1°"))
        self.pushButton_5.setText(_translate("MainWindow", "-0.5°"))
        self.pushButton_6.setText(_translate("MainWindow", "-0.1°"))

        self.new_calibration_label.setText(
            _translate(
                "MainWindow",
                "Do a new calibration (select wavelength at the top and press <i>Start</i>)"
            )
        )
        self.start_calibration_button.setText(
            _translate("MainWindow", "Start calibration")
        )


# if __name__ == "__main__":
#     import sys

#     app = QtWidgets.QApplication(sys.argv)
#     MainWindow = QtWidgets.QMainWindow()
#     ui = Ui_MainWindow()
#     ui.setupUi(MainWindow)
#     MainWindow.show()
#     sys.exit(app.exec_())