from pylablib.devices import Thorlabs
import atexit

class Polarizer:
    """
    Class for the use of polarizer (ThorLabs PRM1Z8)
    
    """
    def __init__(self) -> None:
        """
        Constructor for initializing polarizer stage
        --> performs homing if not already homed!
        1 step equals ~0.000521° 
        """
        self._closed = False
        self.serial_number = "27004343"
        self.step_conversion = 360 / 691071
        connected_devices = Thorlabs.list_kinesis_devices()
        if not len(connected_devices):
            raise ConnectionError("Error: No devices connected!")
        print("Found device(s):")
        for device in connected_devices:
            print(f"\t{device[1]} with serial number {device[0]}")
        try:
            self.polarizer = Thorlabs.KinesisMotor(self.serial_number)
            self.polarizer.blink()
        except Thorlabs.ThorlabsError:
            raise Thorlabs.ThorlabsError("The device was probably opened before, please try to close it")
        # registered before the homing check, which used to return early and
        # leave an already homed stage without a close hook
        atexit.register(self.close)

        homing_performed = self.polarizer.is_homed()
        if homing_performed:
            print(f"Stages are already homed, aborting homing procedure...")
            return
        else:
            print(f"Homing has not been done yet, proceeding ...")
            self.polarizer.home()
            self.polarizer.wait_for_home()
            print(f"Moving back to zero degree position ...")
            self.to_zero()

    def move_to(self, target_deg: float = 0) -> None:
        """
        Rotate the polarizer to a specified target point in degree

        Parameters
        ---------
        :param float target_deg: target point of rotation in degree

        Returns
        ---------
        :return: None
        """
        target = target_deg / self.step_conversion
        self.polarizer.setup_velocity(acceleration=100, max_velocity=50e5, scale=False)
        self.polarizer.move_to(min(target, 691071))
        self.polarizer.wait_move()

    def move_by(self, distance_deg: float = 1) -> None:
        """
        Rotate the polarizer by a given angle
        
        Parameters
        ----------
        :param float distance_deg: distance in degree which should be travelled

        Returns
        ----------
        :return: None
        """
        distance = distance_deg / self.step_conversion
        if (self.polarizer.get_position(scale=False) + distance) > 691071:
            print("The polarizer can not move beyond 360°! The polarizer will be rotated to the 360° position ...")
            self.move_to(691054)
        self.polarizer.setup_velocity(acceleration=100, max_velocity=50e5, scale=False)
        self.polarizer.move_by(distance)
        self.polarizer.wait_move()
        
    def to_zero(self) -> None:
        """
        Move the polarizer to zero degree position
        
        Parameters
        ----------
        :param: None

        Returns
        ----------
        :return: None
        """
        self.polarizer.setup_velocity(acceleration=200, max_velocity=2e6, scale=False)
        self.polarizer.move_to(0)
        self.polarizer.wait_move()

    def get_position(self) -> float:
        """
        Return position in degree,
        0 degree is considered home position

        Parameters
        ---------
        :param: None

        Returns
        ---------
        :return float: Current position of the polarizer in degree
        """
        return self.polarizer.get_position(scale=False) * self.step_conversion
    
    def stop(self) -> None:
        """
        Stop any movement of the rotating stage
        
        Parameters
        ----------
        :param: None

        Returns
        ----------
        :return: None
        """
        self.polarizer.stop()
    
    def close(self) -> None:
        """
        Close the connection to the stage

        Does nothing when the connection is already closed, so that the window
        close handler and the atexit hook together close it exactly once.

        Parameters
        ----------
        :param: None

        Returns
        ----------
        :return: None
        """
        if self._closed:
            return
        self._closed = True
        self.polarizer.close()
