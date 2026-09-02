from pathlib import Path
from datetime import datetime
import logging

SESSION_LOGGER_NAME = "PowerControl"
DEVICE_LOGGER_NAME = "PowerControl.device"

# path of the device log of the running session, set by enable_device_logging()
device_logfile = None


def enable_device_logging(log_dir="./logs", level=logging.DEBUG):
    """
    Creates the device transaction log for this session.

    Every command sent to and every answer read back from the powermeter is
    recorded here with millisecond timestamps. This is deliberately a separate
    file from the session log: it is high volume (a calibration produces more
    than 150 entries) and is meant to be grepped, not read top to bottom.

    Safe to call repeatedly, the file handler is only attached once.

    Parameters
    ------------
    :param str log_dir: directory the logfile is written to
    :param int level: logging level of the device log

    Returns
    ------------
    :return: the configured device logger
    """
    global device_logfile

    logger = logging.getLogger(DEVICE_LOGGER_NAME)
    logger.setLevel(level)
    # keep the transaction spam out of the human readable session log
    logger.propagate = False

    if not logger.handlers:
        log_dir = Path(log_dir)
        log_dir.mkdir(exist_ok=True)

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        device_logfile = log_dir / f"device_{timestamp}.log"

        file_handler = logging.FileHandler(device_logfile)
        file_handler.setLevel(level)
        file_handler.setFormatter(
            logging.Formatter(
                "%(asctime)s.%(msecs)03d | %(message)s",
                "%Y-%m-%d %H:%M:%S"
            )
        )
        logger.addHandler(file_handler)

    return logger


class PowerControlLogger:
    """
    Central application logger.
    Creates one logfile per session.
    """

    def __init__(self, log_dir="./logs"):
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(exist_ok=True)

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        logfile = self.log_dir / f"session_{timestamp}.log"

        self.logger = logging.getLogger(SESSION_LOGGER_NAME)
        self.logger.setLevel(logging.INFO)

        # Prevent duplicate handlers if re-instantiated
        if not self.logger.handlers:

            file_handler = logging.FileHandler(logfile)
            file_handler.setLevel(logging.INFO)

            formatter = logging.Formatter(
                "%(asctime)s | %(levelname)s | %(message)s",
                "%Y-%m-%d %H:%M:%S"
            )

            file_handler.setFormatter(formatter)
            self.logger.addHandler(file_handler)

        # device transaction log, needed to diagnose powermeter timeouts
        enable_device_logging(log_dir)

        self.info(f"Log started --> {logfile}")
        self.info(f"Device log --> {device_logfile}")

    # -------------------------------------------------
    # Convenience wrappers
    # -------------------------------------------------
    def info(self, msg):
        self.logger.info(msg)

    def warning(self, msg):
        self.logger.warning(msg)

    def error(self, msg):
        self.logger.error(msg)
