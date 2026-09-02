from ctypes import *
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

class Newport_2936R():
    """
    Class for using Newport powermeters
    """
    def __init__(self):
        # ---- diagnostics ----
        # Passive bookkeeping only, nothing here changes what is sent to the
        # meter. It answers the question "what state was the instrument in when
        # this query timed out?", which the raw error message cannot.
        self._selected_channel = None
        self._channel_switched_at = None
        self._ds_enabled = False
        self._ds_enabled_at = None
        self._stats = {"write": 0, "write_fail": 0,
                       "ask": 0, "ask_fail": 0, "stale_bytes": 0}
        self._read_latencies = []

        # wavelength limits per channel, filled on first use, see
        # _wavelength_limits_for_current_channel()
        self._wavelength_limits = {}

        try:
            self.LIBNAME = "./usbdll.dll" #"C:/Program Files/Newport/Newport USB Driver/Bin/usbdll.dll"
            self.lib = windll.LoadLibrary(self.LIBNAME)
            self.product_id = 0xCEC7
            atexit.register(self.close_device)
        except WindowsError as e:
            print(e)
            sys.exit(1)

        self.open_device_with_product_id()
        # here instrument[0] is the device id, [1] is the model number and [2] is the serial number
        self.instrument = self.get_instrument_list()
        [self.device_id, self.model_number, self.serial_number] = self.instrument
        self.beep()
        self.write("DISP:BRIGHT 1")


    def open_device_with_product_id(self) -> None:
        """
        opens a device with a certain product id

        """
        cproductid = c_int(self.product_id)
        useusbaddress = c_bool(1)  # We will only use deviceids or addresses
        num_devices = c_int()
        try:
            status = self.lib.newp_usb_open_devices(
                cproductid, useusbaddress, byref(num_devices))

            if status != 0:
                self.status = 'Not Connected'
                raise CommandError("Make sure the device is properly connected")
            else:
                #print('Number of devices connected: ' + str(num_devices.value) + ' device/devices')
                self.status = 'Connected'
        except CommandError as e:
            print(e)
            sys.exit(1)


    def close_device(self) -> None:
        """
        Closes the device

        Returns
        ------------
        None
        """
        status = self.lib.newp_usb_uninit_system()  # closes the units
        if status == 0:
            raise CommandError()
        else:
            print('Closed the newport device connection.')


    def get_instrument_list(self):
        arInstruments = c_int()
        arInstrumentsModel = c_int()
        arInstrumentsSN = c_int()
        nArraySize = c_int()
        try:
            status = self.lib.GetInstrumentList(byref(arInstruments), byref(arInstrumentsModel), byref(arInstrumentsSN),
                                                byref(nArraySize))
            if status != 0:
                raise CommandError('Cannot get the instrument_list')
            else:
                instrument_list = [arInstruments.value,
                                   arInstrumentsModel.value, arInstrumentsSN.value]
                print('Arrays of Device IDs: Model numbers: Serial Numbers: ' + str(instrument_list))
                return instrument_list
        except CommandError as e:
            print(e)


    def ask(self, query_string) -> str:
        """
        Write a query and read the response from the device

        :param query_string: Check Manual for commands, ex '*IDN?'
        :return: None
        :raise CommandError:
        """
        stale_bytes, stale_reads = self._flush_input()
        query = create_string_buffer(query_string.encode("utf-8"))
        leng = c_ulong(sizeof(query))
        cdevice_id = c_long(self.device_id)

        self._stats["ask"] += 1
        # state at the moment of the query, not after it failed
        context = self._context()
        stale = f"stale={stale_bytes}B/{stale_reads}"

        t_send = time.perf_counter()
        status = self.lib.newp_usb_send_ascii(
            self.device_id, byref(query), leng)
        send_ms = (time.perf_counter() - t_send) * 1e3
        if status != 0:
            self._stats["ask_fail"] += 1
            DEVICE_LOG.warning(
                f"ASK   | FAIL@send | send={send_ms:7.1f} ms | send_status={status} | "
                f"{stale} | {context} | {query_string!r}")
            SESSION_LOG.warning(
                f"Powermeter rejected query {query_string!r} "
                f"(send status {status}, {context})")
            raise CommandError(
                'Something apperars to be wrong with your query string')
        else:
            pass
        time.sleep(0.2)
        response = create_string_buffer(b'\x00' * 1024)
        leng = c_ulong(1024)
        read_bytes = c_ulong()
        t_read = time.perf_counter()
        status = self.lib.newp_usb_get_ascii(
            cdevice_id, byref(response), leng, byref(read_bytes))
        read_ms = (time.perf_counter() - t_read) * 1e3
        if status != 0:
            self._stats["ask_fail"] += 1
            DEVICE_LOG.warning(
                f"ASK   | FAIL@read | send={send_ms:7.1f} ms read={read_ms:7.1f} ms | "
                f"read_status={status} read_bytes={read_bytes.value} | "
                f"{stale} | {context} | {query_string!r}")
            SESSION_LOG.warning(
                f"Powermeter did not answer {query_string!r} within the 200 ms wait "
                f"(read status {status} after {read_ms:.0f} ms, {context})")
            raise CommandError(
                'Connection error or Something apperars to be wrong with your query string')
        else:
            raw = response.value[0:read_bytes.value]
            try:
                answer = raw.decode().rstrip('\r\n')
            except UnicodeDecodeError:
                # undecodable bytes mean command and answer ran out of step
                DEVICE_LOG.warning(
                    f"ASK   | GARBAGE   | send={send_ms:7.1f} ms read={read_ms:7.1f} ms | "
                    f"raw={raw!r} | {stale} | {context} | {query_string!r}")
                SESSION_LOG.warning(
                    f"Powermeter returned undecodable data for {query_string!r}: {raw!r}")
                raise

        self._read_latencies.append(read_ms)
        DEVICE_LOG.debug(
            f"ASK   | ok        | send={send_ms:7.1f} ms read={read_ms:7.1f} ms | "
            f"read_bytes={read_bytes.value} | {stale} | {context} | "
            f"{query_string!r} -> {answer!r}")
        return answer


    def write(self, command_string: str) -> None:
        """
        Write a string to the device

        :param str command_string: Name of the string to be sent. Check manual for available commands
        :raise CommandError: command string not found or connection issue
        :return: None
        """
        command = create_string_buffer(command_string.encode("utf-8"))
        length = c_ulong(sizeof(command))
        cdevice_id = c_long(self.device_id)

        context = self._context()
        t_send = time.perf_counter()
        status = self.lib.newp_usb_send_ascii(
            cdevice_id, byref(command), length)
        send_ms = (time.perf_counter() - t_send) * 1e3

        self._stats["write"] += 1
        self._track_command(command_string)

        try:
            if status != 0:
                self._stats["write_fail"] += 1
                DEVICE_LOG.warning(
                    f"WRITE | FAIL | {send_ms:7.1f} ms | send_status={status} | "
                    f"{context} | {command_string!r}")
                # this error is swallowed below, but a dropped command
                # desynchronises everything after it, so make it visible
                SESSION_LOG.warning(
                    f"Powermeter did not accept command {command_string!r} "
                    f"(send status {status}, {context})")
                raise CommandError(
                    'Connection error or something apperars to be wrong with your command string')
            else:
                DEVICE_LOG.debug(
                    f"WRITE | ok   | {send_ms:7.1f} ms | {context} | {command_string!r}")
        except CommandError as e:
            print(e)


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
        # Stop acquiring before reading the results. A running data store keeps
        # the instrument busy: measured over a full calibration it raised the
        # response time of every query from well under a millisecond to a
        # median of 190 ms with peaks of 830 ms, close enough to the driver
        # read timeout to explain the sporadic connection errors. Stopping it
        # also means mean and standard deviation are computed over a buffer
        # that no longer changes between the two queries.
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

        Returns
        --------------
        :return tuple[int, int]: (discarded bytes, number of reads). Anything
            other than (0, 0) means a previous query answered late and that
            command and answer are running out of step.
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
            self._channel_switched_at = time.monotonic()
        elif "DS:EN" in cmd:
            enabled = cmd.endswith("1")
            if enabled and not self._ds_enabled:
                # only on the off -> on edge, so that ds_age reports how long
                # the store has been acquiring without ever being stopped
                self._ds_enabled_at = time.monotonic()
            elif not enabled:
                self._ds_enabled_at = None
            self._ds_enabled = enabled

    def _context(self) -> str:
        """
        One line description of the instrument state, added to every log entry.

        ``ds_age`` is how long the data store has been acquiring and
        ``chan_age`` how long ago the channel was switched. If timeouts cluster
        at small ``chan_age`` or large ``ds_age`` the cause is on our side.
        ``thread`` exposes concurrent access from calibration and closed loop.
        """
        now = time.monotonic()
        ds_age = (f"{now - self._ds_enabled_at:.1f}s"
                  if self._ds_enabled_at is not None else "-")
        chan_age = (f"{now - self._channel_switched_at:.1f}s"
                    if self._channel_switched_at is not None else "-")
        return (f"ch={self._selected_channel or '?'} "
                f"ds={'on' if self._ds_enabled else 'off'} "
                f"ds_age={ds_age} chan_age={chan_age} "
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
            f"stale bytes flushed={self._stats['stale_bytes']} | "
            f"read latency {latency}")

        DEVICE_LOG.info(summary)
        SESSION_LOG.info(summary)