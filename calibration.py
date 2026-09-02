from pathlib import Path
from datetime import datetime
import logging
import shutil
import time
import numpy as np
import matplotlib
matplotlib.use("Qt5Agg")
import matplotlib.pyplot as plt
from qbstyles import mpl_style
mpl_style(dark=True)


class PolarizerCalibration:
    """
    Handles waveplate / laser power calibration.
    Data from powermeter A: readings from PM placed at exit pupil
    Data from powermeter B: readings from PM placed inside the optical system
    """

    def __init__(self, calibration_dir="./calibration_files", mode="in-vivo"):
        self.calibration_dir = Path(calibration_dir)
        self.calibration_dir.mkdir(exist_ok=True)
        self.mode = mode
        self.wavelength = None
        self.calibration_data = None
        self.fit_poly_a = None
        self.fit_poly_b = None
        self.calibration_datetime = None
        self.log = logging.getLogger("PowerControl")

    # -------------------------------------------------
    # Calibration recording
    # -------------------------------------------------
    def record(self, wavelength, polarizer, 
               powermeter, progress_callback=None, cancel_flag=None):
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        rotate_steps = np.arange(0, 48, 3)

        power_data_a = []
        power_data_b = []

        total_steps = len(rotate_steps)

        powermeter.reset_stats()
        self.log.info(
            f"Calibration recording started | {wavelength} nm | "
            f"mode: {self.mode} | {total_steps} steps"
        )

        for i, step in enumerate(rotate_steps):
            if cancel_flag and cancel_flag():
                raise RuntimeError("Cancelled")
            if progress_callback:
                progress_callback(i + 1, total_steps, step)

            polarizer.move_to(step)
            time.sleep(1)

            self.log.info(f"Step {i + 1}/{total_steps} | angle={step}° | reading A")
            try:
                _, power_a, _ = powermeter.read_buffer(
                    channel="A", buff_size=300, wavelength=wavelength
                )
            except Exception as e:
                self.log.error(
                    f"Step {i + 1}/{total_steps} | angle={step}° | "
                    f"channel A read failed: {e}"
                )
                powermeter.log_summary(f"aborted at {step}deg, channel A")
                raise
            power_data_a.append(power_a)

            time.sleep(0.5)

            self.log.info(f"Step {i + 1}/{total_steps} | angle={step}° | reading B")
            try:
                _, power_b, _ = powermeter.read_buffer(
                    channel="B", buff_size=300, wavelength=wavelength
                )
            except Exception as e:
                self.log.error(
                    f"Step {i + 1}/{total_steps} | angle={step}° | "
                    f"channel B read failed: {e}"
                )
                powermeter.log_summary(f"aborted at {step}deg, channel B")
                raise
            power_data_b.append(power_b)

            time.sleep(0.5)

            self.log.info(
                f"Step {i + 1}/{total_steps} | angle={step}° | "
                f"A={power_a * 1e3:.4f} mW | B={power_b * 1e6:.3f} uW"
            )

            if power_a <= 1e-6 or power_b <= 0.01e-6:
                self.log.error(
                    f"Implausible reading at {step}°: "
                    f"A={power_a} W, B={power_b} W"
                )
                powermeter.log_summary(f"implausible reading at {step}deg")
                raise ValueError(
                    f"Measurement error at {step}°: "
                    f"A={power_a * 1e3:.4f} mW, B={power_b * 1e6:.3f} uW"
                )


        powermeter.log_summary(f"calibration {wavelength} nm")

        filename = self.calibration_dir / f"{timestamp}_{wavelength}_{self.mode}.txt"
        np.savetxt(filename, [power_data_a, power_data_b, rotate_steps])

        # ---- Archive previous calibrations ----
        self._archive_old_calibrations(
            wavelength=wavelength,
            keep_filename=filename
        )

        return filename

    # -------------------------------------------------
    # Loading calibration data
    # -------------------------------------------------
    def load(self, wavelength):
        matching_files = []

        for f in self.calibration_dir.glob("*.txt"):
            parts = f.stem.split("_")
            if len(parts) < 3:
                continue
            file_wavelength = parts[2]
            file_mode = parts[3] if len(parts) > 3 else None
            if (
                file_wavelength == str(wavelength)
                and file_mode == self.mode
            ):
                matching_files.append(f)

        if not matching_files:
            raise FileNotFoundError()

        matching_files.sort(reverse=True)
        file_path = matching_files[0]
        self.calibration_data = np.loadtxt(file_path)
        self.wavelength = wavelength

        date = datetime.strptime(file_path.stem.split("_")[0], "%Y%m%d").date()
        time_ = datetime.strptime(file_path.stem.split("_")[1], "%H%M%S").time()
        self.calibration_datetime = (date, time_)

        self._build_fit()

        return self.calibration_data, self.calibration_datetime

    # -------------------------------------------------
    # Fit handling
    # -------------------------------------------------
    def _build_fit(self, poly_order=6):
        power_a, power_b, angle_deg = self.calibration_data
        self.fit_poly_a = np.poly1d(np.polyfit(angle_deg, power_a, poly_order))
        self.fit_poly_b = np.poly1d(np.polyfit(angle_deg, power_b, poly_order))

    def angle_for_power(self, P_target):
        if self.fit_poly_a is None:
            raise RuntimeError("Calibration not loaded")

        roots = (self.fit_poly_a - P_target).roots
        roots = roots[np.isreal(roots)].real

        valid = roots[(roots >= 0) & (roots <= 45)]
        if len(valid) == 0:
            raise ValueError("Target power outside calibrated range")

        return float(valid[0])
    
    def refine_angle_with_feedback(self, theta_init, B_target, B_measured, gain=0.5):
        """
        Small correction step based on local slope of B(theta).
        """

        # numerical derivative
        dtheta = 0.1
        slope = (
            self.fit_poly_b(theta_init + dtheta) -
            self.fit_poly_b(theta_init - dtheta)
        ) / (2 * dtheta)

        if abs(slope) < 1e-9:
            return theta_init  # avoid instability

        error = B_target - B_measured

        delta_theta = gain * error / slope

        return theta_init + delta_theta

    # -------------------------------------------------
    # Plot export (GUI-facing)
    # -------------------------------------------------
    def export_plot(
        self,
        angle_est=None,
        P_target=None,
        output_path=None,
        dpi=300
    ):
        """
        Exports calibration plot as PNG for GUI display.
        Returns path to image file.
        """

        if self.calibration_data is None or self.fit_poly_a is None:
            raise RuntimeError("Calibration not loaded")

        power, _, angle_deg = self.calibration_data
        theta_fine = np.linspace(0, 45, 500)

        if output_path is None:
            output_path = (
                self.calibration_dir /
                f"calibration_plot_{self.wavelength}_{self.mode}.png"
            )
        #with plt.xkcd(scale=1.0, length=100, randomness=2):
        plt.figure(figsize=(9, 6))
        plt.plot(theta_fine, self.fit_poly_a(theta_fine) * 1e3, "-", color="tab:orange", label="fit of calibration")
        plt.plot(angle_deg, power * 1e3, "o", color="tab:green", markersize=4, label="calibration data")

        if P_target != None:
            plt.scatter(
                angle_est,
                P_target * 1e3,
                s=300,
                linewidths=2,
                marker="+",
                color="red",
                label="set power"
            )
            plt.hlines(
                P_target * 1e3, 0, angle_est,
                linestyle="dashed", linewidth=2, color="tab:red"
            )
            plt.vlines(
                angle_est, 0, P_target * 1e3,
                linestyle="dashed", linewidth=2, color="tab:red"
            )

        plt.xlabel("Angle of λ/2-plate (deg)")
        plt.ylabel("Power (mW)")
        plt.xticks(np.arange(0, 50, 5))
        plt.grid(linewidth=0.5)
        plt.xlim(0, 46)
        plt.ylim(0, 1.1*np.max(self.calibration_data[0]*1e3))
        plt.legend()
        plt.tight_layout()
        plt.savefig(output_path, dpi=dpi)
        plt.close()

    def _archive_old_calibrations(self, wavelength, keep_filename):
        """
        Moves all older calibration files of the same wavelength
        into the 'obsolete' subfolder.
        """

        obsolete_dir = self.calibration_dir / "obsolete"
        obsolete_dir.mkdir(exist_ok=True)

        pattern = f"*_{wavelength}_{self.mode}.txt"

        for file in self.calibration_dir.glob(pattern):

            # Skip the newly created file
            if file.name == keep_filename.name:
                continue

            target = obsolete_dir / file.name

            try:
                shutil.move(str(file), str(target))
            except Exception as e:
                print(f"Could not archive {file}: {e}")
