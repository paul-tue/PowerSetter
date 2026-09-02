from ctypes import *
from pathlib import Path
import atexit
import logging
import threading
import time
import sys
import numpy as np

# the handlers for these are attached by logger.py, if nobody attaches one the
# records are simply dropped, so newport.py stays usable as a standalone module
DEVICE_LOG = logging.getLogger("PowerControl.device")
SESSION_LOG = logging.getLogger("PowerControl")


class CommandError(Exception):
    """
    The function in the usbdll.dll was not sucessfully evaluated
    """


def find_usb_library() -> str:
    """
    Locates usbdll.dll.

    The path used to be "./usbdll.dll", which is relative to the working
    directory and therefore only correct when the application is started from
    the folder holding the library. A bundled application started by double
    clicking looks in the folder of the executable, found nothing, and quit
    before its window appeared.

    Returns
    ------------
    :return str: full path of the library
    :raise FileNotFoundError: none of the known locations holds the library
    """
    candidates = []

    bundle = getattr(sys, "_MEIPASS", None)
    if bundle:
        # unpacked here when shipped with --add-binary "usbdll.dll;."
        candidates.append(Path(bundle) / "usbdll.dll")
        # or placed next to the executable afterwards
        candidates.append(Path(sys.executable).resolve().parent / "usbdll.dll")

    candidates.append(Path(__file__).resolve().parent / "usbdll.dll")
    candidates.append(
        Path("C:/Program Files/Newport/Newport USB Driver/Bin/usbdll.dll"))

    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)

    raise FileNotFoundError(
        "usbdll.dll was not found. Looked in: "
        + ", ".join(str(c) for c in candidates))

class Newport_2936R():
    """
    Class for using Newport powermeters
    """

    # Minimum gap between two commands, see _pace()
    MIN_COMMAND_INTERVAL = 0.05

    def __init__(self):
        # ---- diagnostics ----
        # Passive bookkeeping only, nothing here changes what is sent to the
        # meter. It answers the question "what state was the instrument in when
        # this query timed out?", which the raw error message cannot.
        self._closed = False
        self._selected_channel = None
        self._ds_enabled = False
        self._last_command_at = 0.0
        self._stats = {"write": 0, "write_fail": 0, "ask": 0, "ask_fail": 0,
                       "reread": 0, "stale_bytes": 0}
        self._read_latencies = []

        # wavelength limits per channel, filled on first use, see
        # _wavelength_limits_for_current_channel()
        self._wavelength_limits = {}

        try:
            self.LIBNAME = find_usb_library()
            self.lib = windll.LoadLibrary(self.LIBNAME)
            self.product_id = 0xCEC7
            atexit.register(self.close_device)
        except OSError as e:
            # raised, not exited on: the caller turns this into a warning and
            # carries on without a powermeter. Quitting here killed the
            # application before its window was ever shown, and with the
            # console suppressed the message went nowhere.
            SESSION_LOG.warning(f"Could not load the Newport usb driver: {e}")
            raise

        self.open_device_with_product_id()
        # here instrument[0] is the device id, [1] is the model number and [2] is the serial number
        self.instrument = self.get_instrument_list()
        [self.device_id, self.model_number, self.serial_number] = self.instrument

        # A session that died between sending a query and reading the answer
        # leaves that answer in the driver buffer, where it would be read as
        # the answer to our first query. Clearing it once at startup is enough,
        # ask() resynchronises on its own from here on.
        discarded, _ = self._flush_input()
        if discarded:
            SESSION_LOG.warning(
                f"Discarded {discarded} bytes left in the powermeter buffer "
                f"by a previous session")

        self.beep()
        self.write("DISP:BRIGHT 1")


    def open_device_with_product_id(self) -> None:
        """
        opens a device with a certain product id

        """
        cproductid = c_int(self.product_id)
        useusbaddress = c_bool(1)  # We will only use deviceids or addresses
        num_devices = c_int()

        status = self.lib.newp_usb_open_devices(
            cproductid, useusbaddress, byref(num_devices))

        # the error is raised, not exited on, so that the application can go on
        # without a powermeter instead of disappearing without a message
        if status != 0:
            self.status = 'Not Connected'
            raise CommandError(
                "Make sure the powermeter is switched on and connected")

        #print('Number of devices connected: ' + str(num_devices.value) + ' device/devices')
        self.status = 'Connected'


    def close_device(self) -> None:
        """
        Closes the device

        Does nothing when the connection is already closed, so that the window
        close handler and the atexit hook together still uninitialise the
        driver exactly once.

        Returns
        ------------
        None
        """
        if self._closed or not hasattr(self, "lib"):
            return
        self._closed = True

        # The return value is deliberately not checked. Unlike the rest of this
        # dll, newp_usb_uninit_system reports no status, and ctypes assumes a
        # c_int return for a function that sets none, so what comes back is
        # whatever the return register happened to hold: an address sized
        # number such as 0x0BB74E30 that says nothing about the call.
        self.lib.newp_usb_uninit_system()  # closes the units

        SESSION_LOG.info("Closed the newport device connection")
        print('Closed the newport device connection.')


    def get_instrument_list(self):
        arInstruments = c_int()
        arInstrumentsModel = c_int()
        arInstrumentsSN = c_int()
        nArraySize = c_int()

        status = self.lib.GetInstrumentList(byref(arInstruments), byref(arInstrumentsModel), byref(arInstrumentsSN),
                                            byref(nArraySize))
        # swallowing this returned None, which then failed to unpack into the
        # device id with a TypeError the caller does not handle
        if status != 0:
            raise CommandError('Cannot get the instrument_list')

        instrument_list = [arInstruments.value,
                           arInstrumentsModel.value, arInstrumentsSN.value]
        print('Arrays of Device IDs: Model numbers: Serial Numbers: ' + str(instrument_list))
        return instrument_list


    def ask(self, query_string, reads: int = 3) -> str:
        """
        Write a query and read the response from the device

        The device regularly answers just after the one second read timeout of
        the driver has expired, measured between 9 and 138 ms too late against
        a budget of 1200 ms. A single read therefore gives up on an answer that
        is already on its way. The read is repeated rather than the query,
        because that answer belongs to the query that was sent and normally
        turns up on the second read within about a tenth of a second.

        :param query_string: Check Manual for commands, ex '*IDN?'
        :param int reads: how many read timeouts to wait for the answer
        :return: the answer of the device
        :raise CommandError: no answer arrived within all of the read attempts
        """
        query = create_string_buffer(query_string.encode("utf-8"))
        leng = c_ulong(sizeof(query))
        cdevice_id = c_long(self.device_id)

        self._stats["ask"] += 1
        # state at the moment of the query, not after it failed
        context = self._context()

        self._pace()
        t_send = time.perf_counter()
        status = self.lib.newp_usb_send_ascii(
            self.device_id, byref(query), leng)
        send_ms = (time.perf_counter() - t_send) * 1e3
        self._last_command_at = time.monotonic()
        if status != 0:
            self._stats["ask_fail"] += 1
            DEVICE_LOG.warning(
                f"ASK   | FAIL@send | send={send_ms:7.1f} ms | send_status={status} | "
                f"{context} | {query_string!r}")
            SESSION_LOG.warning(
                f"Powermeter did not accept the query {query_string!r}")
            raise CommandError(
                'Something apperars to be wrong with your query string')

        time.sleep(0.2)

        response = create_string_buffer(b'\x00' * 1024)
        leng = c_ulong(1024)
        read_bytes = c_ulong()

        # read_ms is the total time waited for the answer, across all reads
        read_ms = 0.0
        answered = False

        for attempt in range(1, reads + 1):
            t_read = time.perf_counter()
            status = self.lib.newp_usb_get_ascii(
                cdevice_id, byref(response), leng, byref(read_bytes))
            read_ms += (time.perf_counter() - t_read) * 1e3

            if status == 0 and read_bytes.value > 0:
                answered = True
                break

            if attempt < reads:
                self._stats["reread"] += 1
                DEVICE_LOG.warning(
                    f"REREAD | no answer to {query_string!r} after "
                    f"{read_ms:7.1f} ms, waiting again | attempt {attempt + 1}/{reads}")

        if not answered:
            self._stats["ask_fail"] += 1
            DEVICE_LOG.warning(
                f"ASK   | FAIL@read | send={send_ms:7.1f} ms read={read_ms:7.1f} ms | "
                f"read_status={status} read_bytes={read_bytes.value} | "
                f"{context} | {query_string!r}")
            SESSION_LOG.warning(
                f"Powermeter did not answer {query_string!r} in {read_ms:.0f} ms, "
                f"giving up")
            # an answer arriving even later would be taken for the answer to
            # the next query, so do not leave it in the buffer
            self._flush_input()
            raise CommandError(
                'Connection error or Something apperars to be wrong with your query string')

        raw = response.value[0:read_bytes.value]
        try:
            answer = raw.decode().rstrip('\r\n')
        except UnicodeDecodeError:
            # undecodable bytes mean command and answer ran out of step
            DEVICE_LOG.warning(
                f"ASK   | GARBAGE   | send={send_ms:7.1f} ms read={read_ms:7.1f} ms | "
                f"raw={raw!r} | {context} | {query_string!r}")
            SESSION_LOG.warning(
                f"Powermeter returned undecodable data for {query_string!r}: {raw!r}")
            self._flush_input()
            raise CommandError(
                'Connection error or Something apperars to be wrong with your query string')

        self._read_latencies.append(read_ms)
        DEVICE_LOG.debug(
            f"ASK   | ok        | send={send_ms:7.1f} ms read={read_ms:7.1f} ms | "
            f"read_bytes={read_bytes.value} | {context} | "
            f"{query_string!r} -> {answer!r}")
        return answer


    def write(self, command_string: str, attempts: int = 3) -> None:
        """
        Write a string to the device

        The device applies back pressure when commands are sent in quick
        succession and now and then does not accept one within the write
        timeout of the driver. This used to be swallowed, so a calibration
        could carry on with an instrument that had never been told to start
        acquiring and record a power of zero. The command is repeated instead,
        which is safe because every command used here only sets state and can
        be sent twice without harm.

        :param str command_string: Name of the string to be sent. Check manual for available commands
        :param int attempts: how often to repeat a command the device does not accept
        :raise CommandError: the device accepted none of the attempts
        :return: None
        """
        command = create_string_buffer(command_string.encode("utf-8"))
        length = c_ulong(sizeof(command))
        cdevice_id = c_long(self.device_id)

        for attempt in range(1, attempts + 1):
            context = self._context()
            self._pace()
            t_send = time.perf_counter()
            status = self.lib.newp_usb_send_ascii(
                cdevice_id, byref(command), length)
            send_ms = (time.perf_counter() - t_send) * 1e3
            self._last_command_at = time.monotonic()
            self._stats["write"] += 1

            if status == 0:
                # only now, a command the device refused changed nothing
                self._track_command(command_string)
                DEVICE_LOG.debug(
                    f"WRITE | ok   | {send_ms:7.1f} ms | {context} | {command_string!r}")
                return

            self._stats["write_fail"] += 1
            DEVICE_LOG.warning(
                f"WRITE | FAIL | {send_ms:7.1f} ms | send_status={status} | "
                f"attempt {attempt}/{attempts} | {context} | {command_string!r}")

        SESSION_LOG.warning(
            f"Powermeter did not accept command {command_string!r} in "
            f"{attempts} attempts, giving up")
        raise CommandError(
            'Connection error or something apperars to be wrong with your '
            f'command string: {command_string!r} was not accepted')


    def _wavelength_limits_for_current_channel(self) -> tuple:
        """
        Wavelength limits of the detector on the currently selected channel.

        The limits belong to the detector and cannot change while it stays
        connected, but each query costs a few hundred milliseconds. They used
        to be asked again for every single reading, which made up 40 percent
        of all queries during a calibration and produced the slowest responses
        of the whole run, so they are cached.

        The cache is per channel because channel A and channel B carry
        different detectors with different ranges.

        Returns
        ------------
        :return tuple[float, float]: (minimum, maximum) wavelength in nanometers
        """
        channel = self._selected_channel

        if channel not in self._wavelength_limits:
            self._wavelength_limits[channel] = (
                float(self.ask('PM:MIN:Lambda?')),
                float(self.ask('PM:MAX:Lambda?'))
            )
            min_lambda, max_lambda = self._wavelength_limits[channel]
            DEVICE_LOG.info(
                f"LIMITS | channel {channel}: "
                f"{min_lambda:.0f} - {max_lambda:.0f} nm, cached")

        return self._wavelength_limits[channel]


    def set_wavelength(self, wavelength) -> None:
        """
        Sets the wavelength on the device

        Parameters
        ------------
        :param float wavelength: wavelength in nanometers to be set

        Returns
        -----------
        :returns: None
        """
        if not isinstance(wavelength, int):
            print('Warning: Wavelength has to be an integer. Converting to integer')
            wavelength = int(wavelength)

        min_lambda, max_lambda = self._wavelength_limits_for_current_channel()

        if min_lambda <= wavelength <= max_lambda:
            self.write("PM:DS:Clear")
            self.write(f'PM:Lambda {wavelength}')
        else:
            print('Wavelength out of range, using the current wavelength')


    def beep(self) -> None:
        """
        Send an acoustic signal.

        Parameters
        -----------
        :param: None

        Returns
        -----------
        :returns: None
        """
        self.write("BEEP 2")


    def set_filtering(self, filter_type: int = 0) -> None:
        """
        Set the filtering on the device

        Parameters
        -----------
        :param: filter_type flag for type of filter method to use:\n 
            \t0: No filtering
            \t1: Analog filter
            \t2: Digital filter
            \t3: Analog and Digital filter

        Returns
        -----------
        :returns: None
        """
        if isinstance(filter_type, int):
            if filter_type == 0:
                self.write('PM:FILT 0')  # no filtering
            elif filter_type == 1:
                self.write('PM:FILT 1')  # Analog filtering
            elif filter_type == 2:
                self.write('PM:FILT 2')  # Digital filtering
            elif filter_type == 1:
                self.write('PM:FILT 3')  # Analog and Digital filtering

        else:  # if user gives a float or string
            print('Wrong datatype for the filter_type. No filtering being performed')
            self.write('PM:FILT 0')  # no filtering


    def read_buffer(self, channel : str = "A",
                    wavelength: float = 730,
                    buff_size: int = 1000, 
                    interval_ms: float = 1,
                    )-> list[float, float, float]:
        """
        Stores the power values at a certain wavelength 
        in the device buffer and returns mean and stdev

        Parameters
        --------------
        :param str channel: selected sensor channel for measurement
        :param float wavelength: wavelength at which this operation should be done
        :param int buff_size: number of readings that will be taken
        :param float interval_ms: time between readings in ms

        Returns
        --------------
        :return list[float, float, float]: [actualwavelength, mean_power, std_power] in [nanometers, Watts, Watts]
        """
        self.select_channel(channel)
        self.set_wavelength(wavelength)
        self.write("PM:DS:Clear")
        self.write(f"PM:DS:SIZE {str(buff_size)}")
        self.write(f"PM:DS:INT {str(interval_ms * 10)}")
        self.write("PM:DS:ENable 1")
        # Waits for the buffer is full or not.
        #while int(self.ask("PM:DS:COUNT?")) < buff_size:
        time.sleep(1e-3 * interval_ms * buff_size + 1)
        # Stop acquiring before reading the results, so that mean and standard
        # deviation are taken from a buffer that no longer changes between the
        # two queries. Without this the store was never switched off at all and
        # kept running for the rest of the session. It does not measurably
        # change how fast the device answers.
        self.write("PM:DS:ENable 0")
        actualwavelength = float(self.ask("PM:Lambda?"))
        mean_power = float(self.ask("PM:STAT:MEAN?"))
        std_power = float(self.ask("PM:STAT:SDEV?"))
        self.write("PM:DS:Clear")
        return [actualwavelength, mean_power, std_power]

    def read_instant_power(self, channel="A", wavelength: float = 700) -> list[float, float]:
        """
        Reads the instanenous power at a selected wavelength (default 700 nm)

        Parameters
        ------------
        :param str channel: selected sensor channel for measurement
        :param float wavelength: wavelength in nanometers

        Returns
        ------------
        :return list: [actual wavelength, power] in [nanometers, Watts]
        """
        self.select_channel(channel)
        self.set_wavelength(wavelength)
        actualwavelength = float(self.ask("PM:Lambda?"))
        power = float(self.ask("PM:Power?"))
        return [actualwavelength, power]


    def sweep(self,
              channel: str = "A",
              start_wavelength: int = 500, 
              end_wavelength: int = 800, 
              interval: int = 5, 
              buff_size: int = 1000, 
              interval_ms: int = 1,
              ) -> list[float, float, float]:
        """
        Sweeps over wavelength and records the power readings. At each wavelength many readings can be made

        Parameters
        -------------
        :param str channel: Sensor channel which is to be used for measurement
        :param int start_wavelength: Start wavelength in nanometers
        :param int end_wavelength: End wavelength in nanometers
        :param int interval: Interval between wavelength measurements in nanometers
        :param int buff_size: Number of readings
        :param int interval_ms: Time betweem readings in ms

        Returns
        --------------
        :return list: [wavelength, mean power, stdev power]
        """
        self.select_channel(channel)
        self.set_filtering()  # make sure there is no filtering
        data = []

        for i in np.arange(start_wavelength,
                   end_wavelength + interval,
                   interval):
            data.extend(self.read_buffer(channel, int(i), buff_size, interval_ms))
            time.sleep(1)
        data = [float(x) for x in data]
        wave = data[0::3]
        power_mean = data[1::3]
        power_std = data[2::3]
        return [wave, power_mean, power_std]

    def sweep_instant_power(self, 
                            channel: str = "A",
                            start_wavelength: int = 500, 
                            end_wavelength: int = 800, 
                            interval: int = 5,
                            ) -> list[float, float]:
        """
        Sweeps over wavelength and records the power readings. only one reading is made

        Parameters
        -------------
        :param str channel: Sensor channel which is to be used for measurement
        :param int start_wavelength: Start wavelength in nanometers
        :param int end_wavelength: End Wavelength in nanometers
        :param int interval: interval between wavelength measurements in nanometers
      
        Returns
        --------------
        :return list: [wavelength, power]
        """

        self.select_channel(channel)
        self.set_filtering(self.device_id)  # make sure there is no filtering
        data = []
        num_of_points = (end_wavelength - start_wavelength) / (1 * interval) + 1
        import numpy as np

        for i in np.linspace(start_wavelength, end_wavelength, num_of_points).astype(int):
            data.extend(self.read_instant_power(i))
            time.sleep(1)
        data = [float(x) for x in data]
        wave = data[0::2]
        power = data[1::2]
        return [wave, power]
    
    
    def select_channel(self, channel: str) -> None:
        """
        Select a sensor channel (A or B).

        Parameters
        --------------
        :param str channel: "A" for channel A, "B" for channel B

        Returns
        -------------
        :return: None
        """
        if channel == "A":
            self.write("PM:CHANnel 1")
        elif channel == "B":
            self.write("PM:CHANnel 2")
        else:
            raise CommandError("This channel is not supported! It's either channel A or B.")


    def console(self) -> None:
        """
        Opens a console to send commands. See the commands in the user manual.
        Type "exit()" to leave the console.

        Parameters
        --------------
        None

        Returns
        --------------
        None

        """
        print('You are connected to the first device with deviceid/usb address ' + str(self.serial_number))
        cmd = ''
        while cmd != 'exit()':
            cmd = input('Newport console, Type exit() to leave> ')
            if cmd.find('?') >= 0:
                answer = self.ask(cmd)
                print(answer)
            elif cmd.find('?') < 0 and cmd != 'exit()':
                self.write(cmd)
        else:
            print("Exiting the Newport console")

    def _flush_input(self):
        """
        Drops whatever is still sitting in the driver read buffer.

        Only for resynchronising after a query failed. It used to run before
        every query, where it never once found anything to discard in 269
        measured queries but blocked for the full one second read timeout of
        the driver each time, which was more than half the runtime of a
        calibration.

        Returns
        --------------
        :return tuple[int, int]: (discarded bytes, number of reads). Anything
            other than (0, 0) means a query answered after it had timed out.
        """
        response = create_string_buffer(b'\x00' * 1024)
        leng = c_ulong(1024)
        read_bytes = c_ulong()
        cdevice_id = c_long(self.device_id)

        discarded = 0
        reads = 0

        while True:
            status = self.lib.newp_usb_get_ascii(
                cdevice_id, byref(response), leng, byref(read_bytes)
            )
            if status != 0 or read_bytes.value == 0:
                break
            discarded += read_bytes.value
            reads += 1
            self._stats["stale_bytes"] += read_bytes.value
            DEVICE_LOG.warning(
                f"FLUSH | discarded {read_bytes.value} stale bytes: "
                f"{response.value[0:read_bytes.value]!r} | {self._context()}")

        return discarded, reads

    # -------------------------------------------------
    # Diagnostics
    # -------------------------------------------------
    def _track_command(self, command_string: str) -> None:
        """
        Records the channel and data store state implied by an outgoing
        command, so that a later timeout can be related to them.
        """
        cmd = command_string.strip().upper()

        if cmd.startswith("PM:CHAN"):
            self._selected_channel = {"1": "A", "2": "B"}.get(cmd[-1], "?")
        elif "DS:EN" in cmd:
            self._ds_enabled = cmd.endswith("1")

    def _pace(self) -> None:
        """
        Keeps a minimum gap between two commands.

        The device drops commands when they arrive faster than it can take
        them. The six commands that set up a measurement used to go out within
        a few milliseconds and their send times climbed through the burst, from
        a tenth of a millisecond to 85 ms and then to the full one second write
        timeout, after which the following query could take more than three
        seconds to answer. Only bursts pay for this, a command that already
        follows a pause is not delayed.
        """
        waiting = self.MIN_COMMAND_INTERVAL - (time.monotonic() - self._last_command_at)
        if waiting > 0:
            time.sleep(waiting)

    def _context(self) -> str:
        """
        One line description of the instrument state, added to every log entry.
        ``thread`` exposes concurrent access from calibration and closed loop.
        """
        return (f"ch={self._selected_channel or '?'} "
                f"ds={'on' if self._ds_enabled else 'off'} "
                f"thread={threading.current_thread().name}")

    def reset_stats(self) -> None:
        """
        Starts a new counting period, call before a calibration.
        """
        self._stats = dict.fromkeys(self._stats, 0)
        self._read_latencies = []

    def log_summary(self, label: str = "") -> None:
        """
        Writes the transaction totals of the current counting period to both
        logs. Call after a calibration to see how healthy the USB link was.
        """
        latencies = sorted(self._read_latencies)
        if latencies:
            median = latencies[len(latencies) // 2]
            p95 = latencies[min(int(len(latencies) * 0.95), len(latencies) - 1)]
            latency = (f"median={median:.0f} ms p95={p95:.0f} ms "
                       f"max={latencies[-1]:.0f} ms")
        else:
            latency = "no successful reads"

        summary = (
            f"Powermeter link summary {label} | "
            f"writes={self._stats['write']} (failed {self._stats['write_fail']}) | "
            f"queries={self._stats['ask']} (failed {self._stats['ask_fail']}) | "
            f"extra reads={self._stats['reread']} | "
            f"late bytes discarded={self._stats['stale_bytes']} | "
            f"read latency {latency}")

        DEVICE_LOG.info(summary)
        SESSION_LOG.info(summary)