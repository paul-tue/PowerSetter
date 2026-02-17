# Laser Power Calibration & Control Application

## Overview

This application provides an integrated graphical user interface for controlling and calibrating laser power in an adaptive optics / microscopy environment. It is designed to interface with rotational stages carrying a λ/2 plate and to acquire optical power measurements via external powermeters.

The software enables reproducible calibration workflows, automated attenuation characterization, and hardware-assisted power adjustment across multiple wavelengths.

The application is implemented in Python using a Qt-based GUI framework (PyQt / PySide).

---

## Core Features

### Hardware Control

* Motorized rotational stage control (λ/2 plate)
* Absolute and relative angle positioning

### Power Measurement

* Dual-channel powermeter readout
* Continuous and discrete acquisition modes
* Wavelength-dependent measurements

### Calibration Workflows

* Automated attenuation scans
* In-vivo vs. ex-vivo setup selection
* Channel-specific analysis (e.g., Channel A)
* Polynomial calibration fitting

### Simulation Mode

If hardware is unavailable, the application continues in a simulation state:

* GUI remains fully operable
* Hardware calls are mocked
* Enables offline development and testing

### Logging & Diagnostics

* Structured logging of hardware events
* Connection success / failure reporting
* Application lifecycle logging (startup / shutdown)
* Calibration traceability

---

## Supported Hardware

| Device Type                | Model                      | Purpose                                  |
| -------------------------- | -------------------------- | ---------------------------------------- |
| Motorized rotational stage | Thorlabs PRM1/MZ8          | λ/2 plate rotation for power attenuation |
| Controller hub             | Thorlabs KEH6              | Stage communication interface            |
| Optical powermeter         | Newport 1936-R             | Laser power acquisition                  |

The software architecture allows additional hardware backends to be added with minimal modification.

---

## Installation

### 1) Clone repository

```bash
git clone <[repo-url](https://github.com/paul-tue/PowerSetter)>
cd <PowerSetter>
```

### 2) Create environment (recommended)

```bash
python -m venv venv
source venv/bin/activate      # Linux / macOS
venv\Scripts\activate         # Windows
```

### 3) Install dependencies

```bash
pip install -r requirements.txt
```

---

## Running the Application

```bash
python powersetterwindow.py
```

On startup the software will attempt to initialize:

* Rotational stage
* Powermeter

If a device cannot be reached, the application logs the issue and continues in simulation mode where applicable.
Power settings can be made without a powermeter being connected.

---

## Typical Workflow

1. Power on hardware (controller hub, stage, powermeter)
2. Launch application
3. Verify connection messages in status bar / logs
4. Select wavelength
5. Run calibration scan
6. Fit attenuation model
7. Store calibration data
8. Use calibrated power control during experiments

---

## Logging

Logs include:

* Hardware connection attempts
* Set power levels
* Calibration runs
* Errors and exceptions
* Application shutdown events

Log files are stored in the configured logging directory.

---


## Known Limitations / Notes

* USB device conflicts (e.g., other control software) may block connections
* Calibration accuracy depends on powermeter zeroing, alignment and laser stability
* Multi-monitor GUI placement may require OS-specific adjustments
* Powermeter may not display the current wavelength when loading a new calibration

---

## Development Notes

The application was developed for laboratory operation including:

* Adaptive optics systems
* Laser scanning microscopy
* Power-sensitive biological imaging


---

## Future Extensions (planned / possible)

* Closed loop power stabilization

---


## Contact

Maintainer: *Paul Gläser / paul.glaeser@uni-tuebingen.de*

---
* GIF workflow demos
* Hardware wiring diagrams
* Calibration theory section
* CLI submodule documentation
