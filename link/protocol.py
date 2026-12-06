"""
TI-Nspire USB protocol implementation.
"""
import errno
import struct
import time
import logging
from typing import Optional, List, Callable, Tuple
from dataclasses import dataclass
from enum import IntEnum

import usb.core
import usb.util

from .screenshot import Screen, decode_screen

logger = logging.getLogger(__name__)  # The logger is created using the module's name

# TI-Nspire USB IDs
VID = 0x0451
PID = 0xE012
PID_CX2 = 0xE022

# Packet constants
PACKET_MAGIC = 0x54FD
HEADER_SIZE = 16  # 6 uint16_t (12 bytes) + 4 uint8_t (4 bytes) = 16 bytes

# CX II wraps NavNet packets in NNSE frames. Wire format reference:
# https://github.com/Vogtinator/libnspire/blob/master/src/cx2.cpp
# (libnspire, GNU GPL v3 or later)
NNSE_HEADER = struct.Struct('>6B3H')
NNSE_HOST = 0xFE
NNSE_DEVICE = 0x01
NNSE_BROADCAST = 0xFF
NNSE_ACK = 0x80
NNSE_ACK_REQUESTED = 0x01
NNSE_MAX_FRAME = NNSE_HEADER.size + 1472
NNSE_READ_SIZE = 1536  # Fits one maximum frame, rounded to a USB packet boundary.
NNSE_USB_PADDING_BOUNDARY = 64


class NNSEService(IntEnum):
    ADDRESS = 0x01
    TIME = 0x02
    STREAM = 0x04
    HANDSHAKE = 0x08


def _nnse_checksum(frame: bytes) -> int:
    """Return the one's-complement checksum of an NNSE frame."""
    if len(frame) % 2:
        frame += b'\0'
    total = sum(word for (word,) in struct.iter_unpack('>H', frame))
    while total >> 16:
        total = (total & 0xFFFF) + (total >> 16)
    return total ^ 0xFFFF


# Address constants
HOST_ADDR = 0x6400
DEVICE_ADDR = 0x6401
HOST_SID_INIT = 0x4003
DEVICE_SID_INIT = 0x4003
HOST_SID_AFTER_INIT = 0x8000

# Service IDs
SERVICE_DEVICE_INFO = 0x4020
SERVICE_SCREENSHOT = 0x4024
SERVICE_DIRECTORY_LIST = 0x4060
SERVICE_KEYPRESSES = 0x4042
# Pointer event types (byte 3 of the event, see Handle._send_pointer)
POINTER_MOVE = 0x01
POINTER_DOWN = 0x02
POINTER_UP = 0x04
SCREEN_WIDTH, SCREEN_HEIGHT = 320, 240
POINTER_EVENT_DELAY = 0.02   # seconds between pointer events that belong together
SCREENSHOT_HEADER = struct.Struct('>BI4xHHBB')

# Directory commands
DIR_CMD_BEGIN = 0x0D
DIR_CMD_ENUM = 0x0E
DIR_CMD_END = 0x0F

# Device info commands
DEVINFO_CMD_NAME = 0x01
DEVINFO_CMD_DEVNAME = 0x02
DEVINFO_CMD_EXTENSIONS = 0x03


class ProtocolError(Exception):
    """Protocol communication error"""
    pass


class NotFoundError(ProtocolError):
    """File or directory does not exist on the calculator"""
    pass


class WriteRejectedError(ProtocolError):
    """The calculator refused to store a file (e.g. not a .tns file)"""
    pass


class ProtocolTimeoutError(ProtocolError):
    """The calculator did not answer in time"""
    pass


class NoDeviceError(Exception):
    """Device not found or disconnected"""
    pass


@dataclass
class Version:
    major: int
    minor: int
    patch: int
    build: int


@dataclass
class LCD:
    width: int
    height: int
    bpp: int
    sample_mode: int


@dataclass
class Info:
    name: str
    id: str
    version: Version
    boot1_version: Version
    boot2_version: Version
    hw_type: str
    clock_speed: int
    lcd: LCD
    os_extension: str
    file_extension: str
    total_storage: int
    free_storage: int
    total_ram: int
    free_ram: int
    run_level: str
    battery: str
    is_charging: bool


@dataclass
class FileInfo:
    name: str
    size: int
    date: int
    is_dir: bool


class Packet:
    """Represents a TI-Nspire packet"""
    def __init__(self):
        self.magic = PACKET_MAGIC
        self.src_addr = HOST_ADDR
        self.src_sid = HOST_SID_INIT
        self.dst_addr = DEVICE_ADDR
        self.dst_sid = DEVICE_SID_INIT
        self.data_checksum = 0
        self.data_size = 0
        self.ack = 0
        self.seq = 1
        self.header_checksum = 0
        self.data = bytearray(254)
        self.bigdata = False
        self.bigdatasize = 0
    
    def set_data(self, data: bytes):
        """Set packet data"""
        data_len = len(data)
        if data_len <= 254:  # Max normal packet size (0xFE = 254, 0xFF = 255 is reserved for bigdata)
            # Normal packet: data_size is the actual size (max 254)
            self.data_size = data_len
            # Ensure data buffer is large enough
            if len(self.data) < data_len:
                self.data = bytearray(254)  # Max normal size
            self.data[:data_len] = data
            self.bigdata = False
            self.bigdatasize = 0
        else:
            # Large packet: data_size = 0xFF, bigdatasize = actual size
            self.data_size = 0xFF
            self.bigdatasize = data_len
            # Ensure data buffer is large enough
            if len(self.data) < data_len:
                self.data = bytearray(data_len)
            self.data[:data_len] = data
            self.bigdata = True
    
    def calculate_header_checksum(self) -> int:
        """Calculate header checksum (sum of all header bytes except checksum)

        This sums all bytes of the header EXCEPT the last byte (header_checksum itself).
        Checksum is calculated on the bytes as they will be transmitted (big-endian).
        """
        # Pack header fields (without checksum) - HEADER_SIZE - 1 bytes
        # Use big-endian since that's how they'll be transmitted
        # data_size must be <= 255 (uint8_t), if bigdata use 0xFF
        data_size_for_header = 0xFF if self.bigdata else min(self.data_size, 0xFF)
        
        # Ensure all uint8_t values are within valid range
        if data_size_for_header > 255:
            raise ProtocolError(f"data_size_for_header > 255: {data_size_for_header}")
        if self.ack > 255:
            raise ProtocolError(f"ack > 255: {self.ack}")
        if self.seq > 255:
            raise ProtocolError(f"seq > 255: {self.seq}")
        
        # Ensure uint8_t values are properly masked
        ack_val = self.ack & 0xFF
        seq_val = self.seq & 0xFF
        data_size_val = data_size_for_header & 0xFF
        
        header_data = struct.pack('>HHHHHHBBB',
            self.magic, self.src_addr, self.src_sid, self.dst_addr,
            self.dst_sid, self.data_checksum, data_size_val, ack_val, seq_val)
        if len(header_data) != HEADER_SIZE - 1:
            raise ProtocolError(f"Header size mismatch: {len(header_data)} != {HEADER_SIZE - 1}")
        return sum(header_data) & 0xFF
    
    def calculate_data_checksum(self) -> int:
        """Calculate data checksum (CRC-like algorithm)."""
        # Use fulldata (data + bigdatasize if bigdata)
        if self.bigdata:
            # fulldata = bigdatasize (4 bytes, big-endian) + bigdata
            data = struct.pack('>I', self.bigdatasize) + bytes(self.data[:self.bigdatasize])
        else:
            # fulldata = data
            data = bytes(self.data[:self.data_size])
        
        chksum = 0
        for byte in data:
            tmp1 = (byte << 8) | (chksum >> 8)
            chksum &= 0xFF
            tmp2 = (((chksum & 0xF) << 4) ^ chksum) << 8
            tmp3 = tmp2 >> 5
            chksum = (tmp3 >> 7) ^ tmp1 ^ tmp2 ^ tmp3
            chksum &= 0xFFFF
        return chksum
    
    def finalize(self):
        """Finalize packet (calculate checksums, convert endian)"""
        self.data_checksum = self.calculate_data_checksum()
        self.header_checksum = self.calculate_header_checksum()
    
    def to_bytes(self) -> bytes:
        """Convert packet to bytes for transmission.

        Header uint16_t fields use network byte order (big-endian).
        """
        self.finalize()
        data_size = self.data_size if not self.bigdata else self.bigdatasize
        # Pack header (big-endian for uint16_t)
        # data_size in header is uint8_t: use 0xFF if bigdata, otherwise actual size (must be <= 255)
        data_size_for_header = 0xFF if self.bigdata else min(self.data_size, 0xFF)
        
        # Ensure all uint8_t values are within valid range and properly masked
        data_size_val = data_size_for_header & 0xFF
        ack_val = self.ack & 0xFF
        seq_val = self.seq & 0xFF
        header_checksum_val = self.header_checksum & 0xFF
        
        header = struct.pack('>HHHHHHBBBB',
            self.magic, self.src_addr, self.src_sid, self.dst_addr,
            self.dst_sid, self.data_checksum, data_size_val, ack_val, seq_val,
            header_checksum_val)
        # Add data
        if self.bigdata:
            # Large NavNet packets carry a four-byte network-order length.
            data = struct.pack('>I', self.bigdatasize) + bytes(self.data[:self.bigdatasize])
        else:
            data = bytes(self.data[:data_size])
        return header + data
    
    @classmethod
    def from_bytes(cls, data: bytes) -> 'Packet':
        """Parse packet from bytes"""
        if len(data) < HEADER_SIZE:
            raise ProtocolError("Packet too short")
        
        p = cls()
        # Unpack header (big-endian)
        (p.magic, p.src_addr, p.src_sid, p.dst_addr, p.dst_sid,
         p.data_checksum, p.data_size, p.ack, p.seq, p.header_checksum) = \
            struct.unpack('>HHHHHHBBBB', data[:HEADER_SIZE])
        
        # Validate magic
        if p.magic != PACKET_MAGIC:
            raise ProtocolError(f"Invalid packet magic: 0x{p.magic:04x}")
        
        # Validate checksums
        # (We'll validate after setting data)
        # Get data size - if data_size == 0xFF, it's bigdata
        if p.data_size == 0xFF:
            # Read the four-byte network-order length after the header.
            if len(data) < HEADER_SIZE + 4:
                raise ProtocolError("Packet too short for bigdata size")
            p.bigdatasize = struct.unpack_from('>I', data, HEADER_SIZE)[0]
            p.bigdata = True
            data_size = p.bigdatasize
            data_offset = HEADER_SIZE + 4
        else:
            # Normal packet
            p.bigdata = False
            p.bigdatasize = 0
            data_size = p.data_size
            data_offset = HEADER_SIZE
        
        if len(data) < data_offset + data_size:
            raise ProtocolError("Packet payload is incomplete")
        p.data[:data_size] = data[data_offset:data_offset + data_size]
        
        # Validate checksums
        header_chksum = p.calculate_header_checksum()
        if p.header_checksum != header_chksum:
            raise ProtocolError(f"Header checksum mismatch: {p.header_checksum} != {header_chksum}")
        
        data_chksum = p.calculate_data_checksum()
        if p.data_checksum != data_chksum:
            raise ProtocolError(f"Data checksum mismatch: {p.data_checksum:04x} != {data_chksum:04x}")
        
        return p


class Handle:
    """Handle for TI-Nspire calculator communication"""
    
    CONFIGURATION = 1
    INTERFACE = 0
    TIMEOUT = 10000  # 10 seconds
    
    def __init__(self, device: usb.core.Device):
        self.device = device
        self.handle: Optional[usb.core.Device] = None
        self._initialized = False
        self.is_cx2 = device.idProduct == PID_CX2
        self.host_addr = HOST_ADDR
        self.device_addr = DEVICE_ADDR
        self.host_sid = HOST_SID_INIT
        self.device_sid = DEVICE_SID_INIT
        self.seq = 1
        self.connected = False
        # Set when a transfer timed out or failed: the conversation with the
        # calculator is out of step and must not be continued (sending more
        # commands on it made the calculator drop off the USB bus).
        self.broken = False
        self.ENDPOINT_OUT = 0x01
        self.ENDPOINT_IN = 0x81
        self._out_max_packet = 64
        # Data packets that arrived while waiting for an ACK (already ACKed)
        self._rx_queue: List[Packet] = []
        self._nnse_seq = 0
        self._nnse_buffer = bytearray()
        self._nnse_short_read = False
        self._find_endpoints()
    
    def _find_endpoints(self):
        """Find bulk transfer endpoints"""
        try:
            cfg = self.device.get_active_configuration()
            intf = cfg[(self.INTERFACE, 0)]
            
            for ep in intf:
                ep_addr = ep.bEndpointAddress
                if usb.util.endpoint_direction(ep_addr) == usb.util.ENDPOINT_OUT:
                    self.ENDPOINT_OUT = ep_addr
                    self._out_max_packet = ep.wMaxPacketSize or 64
                elif usb.util.endpoint_direction(ep_addr) == usb.util.ENDPOINT_IN:
                    self.ENDPOINT_IN = ep_addr
        except:
            pass
    
    def _ensure_open(self):
        """Ensure device is open and configured"""
        if self.handle is None:
            try:
                # Reset device first
                try:
                    self.device.reset()
                    time.sleep(0.1)  # Give device time to reset
                except:
                    pass
                
                # Try to release interface first if it's already claimed
                try:
                    usb.util.release_interface(self.device, self.INTERFACE)
                except:
                    pass
                
                # Set configuration
                try:
                    self.device.set_configuration(self.CONFIGURATION)
                except usb.core.USBError as e:
                    if e.errno != errno.EBUSY:  # already configured
                        raise

                # Claim interface
                try:
                    usb.util.claim_interface(self.device, self.INTERFACE)
                except usb.core.USBError as e:
                    if e.errno == errno.EBUSY:  # Resource busy
                        # Try to detach kernel driver
                        try:
                            if self.device.is_kernel_driver_active(self.INTERFACE):
                                self.device.detach_kernel_driver(self.INTERFACE)
                            usb.util.claim_interface(self.device, self.INTERFACE)
                        except:
                            raise ProtocolError(f"Failed to claim interface (resource busy): {e}")
                    else:
                        raise
                
                self.handle = self.device
            except usb.core.USBError as e:
                raise ProtocolError(f"Failed to open device: {e}")
    
    def _bulk_write(self, data: bytes) -> int:
        """Write data via bulk transfer"""
        self._ensure_open()
        try:
            ret = self.handle.write(self.ENDPOINT_OUT, data, self.TIMEOUT)
            # Transfers that are an exact multiple of the endpoint max packet
            # size must be terminated with a zero-length packet, otherwise the
            # calculator's USB stack waits forever and drops the command.
            if not self.is_cx2 and data and len(data) % self._out_max_packet == 0:
                self.handle.write(self.ENDPOINT_OUT, b'', self.TIMEOUT)
            return ret
        except usb.core.USBError as e:
            # pyusb maps libusb errors to the platform's errno values
            if e.errno == errno.ENODEV:
                raise NoDeviceError("Device disconnected")
            self.broken = True
            if e.errno == errno.ETIMEDOUT:
                raise ProtocolTimeoutError("Operation timed out")
            raise ProtocolError(f"Write failed: {e}")
    
    def _bulk_read(self, length: int) -> bytes:
        """Read data via bulk transfer"""
        self._ensure_open()
        try:
            data = bytes(self.handle.read(self.ENDPOINT_IN, length, self.TIMEOUT))
            if logger.isEnabledFor(logging.DEBUG):
                logger.debug(f"RX {len(data)}: {data.hex()}")
            return data
        except usb.core.USBError as e:
            if e.errno == errno.ENODEV:
                raise NoDeviceError("Device disconnected")
            self.broken = True
            if e.errno == errno.ETIMEDOUT:
                raise ProtocolTimeoutError("Operation timed out")
            raise ProtocolError(f"Read failed: {e}")

    def _nnse_write(self, service: int, payload: bytes = b'', *, flags: int = 0,
                    source: int = NNSE_HOST, destination: int = NNSE_DEVICE,
                    seq: Optional[int] = None, misc: int = 0, reserved: int = 0):
        length = NNSE_HEADER.size + len(payload)
        if length > NNSE_MAX_FRAME:
            raise ProtocolError(f"CX II frame too large: {length} bytes")
        if seq is None:
            seq = self._nnse_seq
            self._nnse_seq = (seq + 1) & 0xFFFF
        header = NNSE_HEADER.pack(misc, service, source, destination, reserved,
                                  flags, length, seq, 0)
        checksum = _nnse_checksum(header + payload)
        frame = header[:-2] + struct.pack('>H', checksum) + payload
        if self._bulk_write(frame) != length:
            raise ProtocolError("Incomplete CX II USB write")

    def _nnse_fill(self, length: int):
        while len(self._nnse_buffer) < length:
            data = self._bulk_read(NNSE_READ_SIZE)
            self._nnse_buffer.extend(data)
            self._nnse_short_read = len(data) < NNSE_READ_SIZE

    def _nnse_read(self) -> Tuple[int, int, bytes]:
        """Read one addressed frame and acknowledge it if requested."""
        while True:
            self._nnse_fill(NNSE_HEADER.size)
            misc, service, source, destination, reserved, flags, length, seq, _ = (
                NNSE_HEADER.unpack_from(self._nnse_buffer)
            )
            if not NNSE_HEADER.size <= length <= NNSE_MAX_FRAME:
                self._nnse_buffer.clear()
                raise ProtocolError(f"Invalid CX II frame length: {length}")
            self._nnse_fill(length)
            frame = bytes(self._nnse_buffer[:length])
            consumed = length
            # CX II can append one byte outside the frame when its length is
            # a multiple of 64. Only consume it at the end of a USB transfer.
            if (self._nnse_short_read and length % NNSE_USB_PADDING_BOUNDARY == 0
                    and len(self._nnse_buffer) == length + 1):
                consumed += 1
            del self._nnse_buffer[:consumed]
            if _nnse_checksum(frame) != 0:
                raise ProtocolError("CX II frame checksum mismatch")
            if destination not in (NNSE_HOST, NNSE_BROADCAST):
                continue
            if not service & NNSE_ACK and flags & NNSE_ACK_REQUESTED:
                self._nnse_write(service | NNSE_ACK, flags=flags & ~NNSE_ACK_REQUESTED,
                                 source=destination, destination=source, seq=seq,
                                 misc=misc, reserved=reserved)
            return service, seq, frame[NNSE_HEADER.size:]

    def _nnse_control(self, service: int, payload: bytes) -> bool:
        """Answer calculator control requests. Return True after time sync."""
        if service == NNSEService.ADDRESS and len(payload) == 65 and payload[0] == 0:
            # Some units ignore the first address assignment after reconnecting.
            for _ in range(2):
                self._nnse_write(service, b'\x80')
        elif service == NNSEService.TIME and payload == b'\x00':
            self._nnse_write(service, struct.pack('>BI16x', 0x80, int(time.time())))
            return True
        elif service == NNSEService.HANDSHAKE and payload == b'\x01':
            self._nnse_write(service, b'\x81\x03')
        return False

    def _nnse_send_packet(self, data: bytes):
        seq = self._nnse_seq
        self._nnse_write(NNSEService.STREAM, data, flags=NNSE_ACK_REQUESTED)
        while True:
            service, response_seq, payload = self._nnse_read()
            if service == (NNSEService.STREAM | NNSE_ACK) and response_seq == seq:
                return
            if service == NNSEService.STREAM:
                self._rx_queue.append(Packet.from_bytes(payload))
            else:
                self._nnse_control(service, payload)

    def _read_packet(self) -> Packet:
        if not self.is_cx2:
            return Packet.from_bytes(self._bulk_read(512))
        while True:
            service, _, payload = self._nnse_read()
            if service == NNSEService.STREAM:
                return Packet.from_bytes(payload)
            self._nnse_control(service, payload)

    def _initialize(self):
        """Initialize communication with calculator"""
        if self._initialized:
            return
        
        try:
            self._ensure_open()
            
            if self.is_cx2:
                while True:
                    service, _, payload = self._nnse_read()
                    if self._nnse_control(service, payload):
                        break
            else:
                # Wait for address request from device (sent after USB reset)
                logger.debug("Waiting for address request from device...")
                data = self._bulk_read(512)
                if len(data) >= HEADER_SIZE:
                    pkt = Packet.from_bytes(data)
                    logger.debug(f"Received address request: {pkt.src_sid:04x}")
            
            # Send initialization packet
            logger.debug("Sending initialization packet...")
            pkt = Packet()
            pkt.src_addr = self.host_addr
            pkt.dst_addr = self.device_addr
            pkt.src_sid = self.host_sid
            pkt.dst_sid = self.device_sid
            pkt.seq = self.seq if not self.is_cx2 else 0
            pkt.set_data(bytes([0x64, 0x01, 0xFF, 0x00]))
            
            if self.is_cx2:
                self._nnse_send_packet(pkt.to_bytes())
            else:
                self._bulk_write(pkt.to_bytes())
            
            # Update host SID after init
            self.host_sid = HOST_SID_AFTER_INIT
            
            self._initialized = True
            logger.debug("Device initialized")
        except (NoDeviceError, ProtocolError):
            self.close()
            raise
    
    def _make_ack(self, pkt: Packet, nack: bool = False) -> Packet:
        """Build an ACK/NACK packet in response to a received packet."""
        ack = Packet()
        ack.src_addr = self.host_addr
        ack.dst_addr = self.device_addr
        ack.src_sid = 0xD3 if nack else (0xFF if pkt.seq else 0xFE)
        ack.dst_sid = pkt.src_sid
        ack.seq = pkt.seq
        ack.ack = 0x0A
        ack.set_data(struct.pack('>H', pkt.dst_sid))
        return ack
    
    def _handle_unknown(self, pkt: Packet):
        """Handle a packet not addressed to us.

        ACK disconnection requests, NACK everything else.
        """
        if pkt.dst_sid == 0x40DE:  # Disconnection
            logger.debug("ACKing disconnection request")
            ack = self._make_ack(pkt)
        else:
            logger.debug(f"NACKing spurious packet (dst_sid=0x{pkt.dst_sid:04x})")
            ack = self._make_ack(pkt, nack=True)
        if self.is_cx2:
            self._nnse_send_packet(ack.to_bytes())
        else:
            self._bulk_write(ack.to_bytes())
    
    def _packet_send(self, pkt: Packet, src_sid: Optional[int] = None) -> None:
        """Send a packet and wait for its ACK."""
        self._ensure_open()
        pkt.src_addr = self.host_addr
        pkt.dst_addr = self.device_addr
        pkt.src_sid = src_sid if src_sid is not None else self.host_sid
        pkt.dst_sid = self.device_sid
        pkt.seq = self.seq if not self.is_cx2 else 0
        
        data = pkt.to_bytes()
        if logger.isEnabledFor(logging.DEBUG):
            logger.debug(f"TX {len(data)} seq={pkt.seq}: {data.hex()}")
        if self.is_cx2:
            self._nnse_send_packet(data)
            return
        self._bulk_write(data)
        
        # Wait for an ACK packet while also NACKing spurious packets.
        while True:
            resp = Packet.from_bytes(self._bulk_read(512))
            if resp.dst_sid == self.host_sid:
                if resp.src_sid in (0xFF, 0xFE):
                    self.seq = (self.seq + 1) & 0xFF
                    if not self.seq:
                        self.seq = 1
                    logger.debug(f"ACK received, new seq={self.seq}")
                    return
                if resp.src_sid == 0xD3:
                    raise ProtocolError("Packet NACKed by device")
                # The device sent the command response before the ACK of our
                # command packet. It will not resend it, so ACK it and queue
                # it for the next _packet_recv call.
                logger.debug("Queued early response packet received while waiting for ACK")
                self._bulk_write(self._make_ack(resp).to_bytes())
                self._rx_queue.append(resp)
            else:
                self._handle_unknown(resp)
    
    def _packet_recv(self) -> Packet:
        """Receive (and ACK) a packet addressed to us."""
        self._ensure_open()
        while True:
            queued = bool(self._rx_queue)
            resp = self._rx_queue.pop(0) if queued else self._read_packet()
            if resp.dst_sid == self.host_sid:
                if not self.is_cx2 and not queued:
                    self._bulk_write(self._make_ack(resp).to_bytes())
                return resp
            self._handle_unknown(resp)
    
    def _prepare_filesystem_op(self):
        """Ensure the session is initialized and no service is connected."""
        self._initialize()
        if self.connected:
            self._service_disconnect()

    def _service_connect(self, sid: int):
        """Connect to a service"""
        if self.connected:
            raise ProtocolError("Already connected to a service")
        self.connected = True
        self.device_sid = sid
    
    def _service_disconnect(self):
        """Disconnect from current service"""
        if not self.connected:
            return
        
        try:
            pkt = Packet()
            pkt.set_data(struct.pack('>H', self.host_sid))  # Big-endian
            # src_sid 0x40DE marks this packet as a service disconnection
            self._packet_send(pkt, src_sid=0x40DE)
        except (NoDeviceError, ProtocolError) as e:
            # Device disconnected or timeout is OK during disconnect
            logger.debug(f"Error during service disconnect (may be normal): {e}")
        except Exception as e:
            logger.warning(f"Error during service disconnect: {e}")
        finally:
            self.connected = False
            self.host_sid += 1
            # Any unconsumed packet from the closed session is stale
            self._rx_queue.clear()
    
    def _data_write(self, data: bytes):
        """Write data to current service"""
        if len(data) > self.packet_max_datasize():
            # A longer payload would need a "bigdata" packet, which only the
            # CX II understands: refuse instead of confusing the calculator.
            raise ProtocolError(f"Command too long ({len(data)} bytes): "
                                f"path or name too long")
        pkt = Packet()
        pkt.set_data(data)
        self._packet_send(pkt)

    def _data_read(self, maxlen: int) -> bytes:
        """Read data from current service"""
        pkt = self._packet_recv()
        data_size = pkt.data_size if pkt.data_size != 0xFF else pkt.bigdatasize
        return bytes(pkt.data[:min(data_size, maxlen)])

    # Battery status codes (libnspire: enum nspire_battery)
    _BATTERY_STATUS = {0x00: "Powered", 0xF1: "Low", 0x7F: "Ok"}
    # Hardware type codes (libnspire: enum nspire_type)
    _HW_TYPES = {0x0E: "Cas", 0x1E: "NonCas", 0x0F: "CasCx", 0x1F: "NonCasCx"}
    # Run levels (libnspire: enum nspire_runlevel)
    _RUN_LEVELS = {1: "Recovery", 2: "Os"}

    @staticmethod
    def _cstring(buffer: bytes, start: int, end: Optional[int] = None) -> str:
        """Decode a NUL-terminated string found in buffer[start:end]."""
        raw = buffer[start:end]
        nul = raw.find(b'\x00')
        if nul >= 0:
            raw = raw[:nul]
        return raw.decode('utf-8', errors='ignore')

    @staticmethod
    def _parse_version(raw: bytes) -> Version:
        """Decode a 4-byte version: major, minor*10 + patch, build (u16 BE).

        For example OS 4.5.3.14 is sent as 04 35 00 0E (0x35 = 53).
        """
        if len(raw) < 4:
            return Version(0, 0, 0, 0)
        return Version(raw[0], raw[1] // 10, raw[1] % 10, (raw[2] << 8) | raw[3])

    @classmethod
    def _parse_info(cls, devinfo: bytes, name_buffer: bytes,
                    ext_buffer: bytes) -> Info:
        """Parse the replies of the device info service (0x4020).

        devinfo is the reply to command 0x01: one status byte followed by the
        packed struct deviceinfo_01, whose multi-byte fields are big-endian:

            0 flash_free u64     8 flash_total u64   16 ram_free u64
           24 ram_total u64     32 batt_lvl u8       33 padding u8
           34 is_charging u8    35 clock_speed u8    36 p_version[4]
           40 boot1_version[4]  44 boot2_version[4]  48 h_version u32
           52 run_level u16     54 lcd_x u16         56 lcd_y u16
           58 lcd_width u16     60 lcd_height u16    62 lcd_bbp u8
           63 lcd_sample_mode u8  64 device u8       65 electronic_id[17]
           82 full_electronic_id[27]
        """
        d = devinfo[1:]
        if len(d) < 32:
            raise ProtocolError("Device info response too short")

        def u8(offset: int, default: int = 0) -> int:
            return d[offset] if offset < len(d) else default

        def u16(offset: int) -> int:
            return struct.unpack_from('>H', d, offset)[0] if offset + 2 <= len(d) else 0

        flash_free, flash_total, ram_free, ram_total = struct.unpack_from('>QQQQ', d, 0)
        batt_lvl = u8(32, 0xFF)
        run_level = u16(52)

        if len(d) > 64:
            hw_type = cls._HW_TYPES.get(d[64], f"Unknown(0x{d[64]:02x})")
        else:
            hw_type = "Unknown"

        # Reply to 0x02: status byte + device name
        name = cls._cstring(name_buffer, 1) or "TI-Nspire"

        # Reply to 0x03: status byte + document extension + OS extension
        extensions = ext_buffer[1:].split(b'\x00')
        file_ext = extensions[0].decode('utf-8', errors='ignore') if extensions[0] else ".tns"
        os_ext = (extensions[1].decode('utf-8', errors='ignore')
                  if len(extensions) > 1 and extensions[1] else ".tcc")

        return Info(
            name=name,
            id=cls._cstring(d, 65, 82) or "Unknown",
            version=cls._parse_version(d[36:40]),
            boot1_version=cls._parse_version(d[40:44]),
            boot2_version=cls._parse_version(d[44:48]),
            hw_type=hw_type,
            clock_speed=u8(35),
            lcd=LCD(u16(58), u16(60), u8(62), u8(63)),
            os_extension=os_ext,
            file_extension=file_ext,
            total_storage=flash_total,
            free_storage=flash_free,
            total_ram=ram_total,
            free_ram=ram_free,
            run_level=cls._RUN_LEVELS.get(run_level, f"Unknown({run_level})"),
            battery=cls._BATTERY_STATUS.get(batt_lvl, "Unknown"),
            is_charging=bool(u8(34))
        )

    def info(self) -> Info:
        """Get calculator information"""
        self._prepare_filesystem_op()

        try:
            self._service_connect(SERVICE_DEVICE_INFO)

            # Command 0x01: device information (struct deviceinfo_01)
            self._data_write(bytes([DEVINFO_CMD_NAME]))
            devinfo = self._data_read(253)

            # Command 0x02: device name
            self._data_write(bytes([DEVINFO_CMD_DEVNAME]))
            name_buffer = self._data_read(253)

            # Command 0x03: file and OS extensions
            self._data_write(bytes([DEVINFO_CMD_EXTENSIONS]))
            ext_buffer = self._data_read(253)
        finally:
            self._service_disconnect()

        return self._parse_info(devinfo, name_buffer, ext_buffer)
    
    def capture_screenshot(self) -> bytes:
        """Capture the current calculator screen and return a PNG."""
        return self.capture_screen().to_png()

    def capture_screen(self) -> Screen:
        """Capture the current calculator screen and return its pixels."""
        self._initialize()
        if self.connected:
            self._service_disconnect()
        self._service_connect(SERVICE_SCREENSHOT)
        try:
            self._data_write(b'\x00')
            header = self._data_read(SCREENSHOT_HEADER.size)
            if len(header) != SCREENSHOT_HEADER.size or header[0] != 0x01:
                raise ProtocolError(f"Invalid screenshot header: {header.hex(' ')}")
            _, size, width, height, bpp, _ = SCREENSHOT_HEADER.unpack(header)
            pixels = width * height
            if bpp not in (4, 16):
                raise ProtocolError(f"Unsupported screenshot pixel depth: {bpp}")
            if not (0 < pixels <= 1024 * 1024) or pixels % 2:
                raise ProtocolError(f"Invalid screenshot dimensions: {width}×{height}")
            # Each RLE group encodes two pixels and can add at most one count byte.
            if not 0 < size <= pixels * bpp // 8 + pixels // 2:
                raise ProtocolError(f"Invalid screenshot data size: {size}")

            compressed = bytearray()
            while len(compressed) < size:
                chunk = self._data_read(self.packet_max_datasize())
                if len(chunk) < 2 or chunk[0] != 0x02:
                    raise ProtocolError("Invalid screenshot data packet")
                compressed.extend(chunk[1:])
                if len(compressed) > size:
                    raise ProtocolError("Screenshot data exceeds its declared size")
        finally:
            self._service_disconnect()

        try:
            return decode_screen(width, height, bpp, compressed)
        except ValueError as error:
            raise ProtocolError(str(error)) from error

    def _send_event(self, event: bytes):
        """Send one 25-byte input event on the key press service (0x4042).

        - Packet 1: 01 00 00 80
        - Packet 2: 00 + the event
        The calculator only acknowledges the packets: there is no reply.
        One service session carries ONE event: further events in the same
        session are ignored (found by experiment on a CX CAS, OS 4.5.3).
        """
        if len(event) != 25:
            raise ValueError("An input event is 25 bytes long")
        self._initialize()
        if self.connected:
            self._service_disconnect()
        self._service_connect(SERVICE_KEYPRESSES)
        try:
            self._data_write(b'\x01\x00\x00\x80')
            self._data_write(b'\x00' + event)
        finally:
            self._service_disconnect()

    def send_key(self, code: int):
        """Press a key on the calculator, as if pressed on its keypad.

        - Service: 0x4042 (key presses; not documented by TI).  Packet format
          from libticalcs (TiLP project), nsp_cmd.cc, nsp_cmd_s_key,
          Copyright (C) 1999-2005 Romain Liévin, GNU GPL v2 or later
          (https://github.com/debrouxl/tilibs)
        - Packet 1: 01 00 00 80
        - Packet 2: 00 + 25 bytes: [3]=0x08, [4]=0x02 and the 24-bit key code
          (see link/keys.py) in bytes [5] (high), [7] (middle), [23] (low)
        The calculator only acknowledges the packets: there is no reply.
        """
        if not 0 <= code <= 0xFFFFFF:
            raise ValueError(f"Invalid key code: {code:#x}")
        event = bytearray(25)
        event[3] = 0x08
        event[4] = 0x02
        event[5] = (code >> 16) & 0xFF
        event[7] = (code >> 8) & 0xFF
        event[23] = code & 0xFF
        self._send_event(bytes(event))

    def _send_pointer(self, kind: int, x: int, y: int):
        """Send one touchpad pointer event at a point of the calculator screen.

        Same service and packets as send_key (the 25-byte event of packet 2):
        - [3] = event type, a bitmask: POINTER_MOVE (0x01) shows the pointer
          at the point, POINTER_DOWN (0x02) presses the OK / click button,
          POINTER_UP (0x04) releases it
        - [4] = 0x01
        - [11:13] = x and [15:17] = y, 16-bit little-endian screen pixels
          (x 0-319, y 0-239, as in a screenshot)
        Found by experiment on a TI-Nspire CX CAS (OS 4.5.3).  x is a 16-bit
        little-endian integer: the earlier assumption of big-endian 32-bit
        fields at [8:12] and [12:16] only looked right below 256, where the
        low byte lands in the same place (x >= 256 was read as x - 256).
        The events go in separate service sessions (see _send_event).
        """
        if kind not in (POINTER_MOVE, POINTER_DOWN, POINTER_UP):
            raise ValueError(f"Invalid pointer event: {kind:#x}")
        if not 0 <= x < SCREEN_WIDTH or not 0 <= y < SCREEN_HEIGHT:
            raise ValueError(f"Point outside the screen: ({x}, {y})")
        event = bytearray(25)
        event[3] = kind
        event[4] = 0x01
        event[11:13] = struct.pack('<H', x)
        event[15:17] = struct.pack('<H', y)
        self._send_event(bytes(event))

    def move_pointer(self, x: int, y: int):
        """Move the touchpad pointer to a point of the calculator screen.

        The pointer appears there (a key press hides it again).  Does not click.
        """
        self._send_pointer(POINTER_MOVE, x, y)

    def click(self, x: int, y: int):
        """Press and release OK (the click button) at a point of the screen.

        Does NOT move the pointer first: the click lands where the pointer
        event says, but call move_pointer to show the pointer there.  An UP
        alone does not click: DOWN then UP does, and the effect (e.g.
        selecting a file in the Documents browser) appears after the UP.
        Each event goes in its own service session.  On a CX CAS (OS 4.5.3) no
        delay between them was needed; POINTER_EVENT_DELAY is a safety margin.
        """
        if not 0 <= x < SCREEN_WIDTH or not 0 <= y < SCREEN_HEIGHT:
            raise ValueError(f"Point outside the screen: ({x}, {y})")
        self._send_pointer(POINTER_DOWN, x, y)
        time.sleep(POINTER_EVENT_DELAY)
        self._send_pointer(POINTER_UP, x, y)

    @staticmethod
    def _parse_dir_entry(buffer: bytes) -> Optional[FileInfo]:
        """Parse a directory listing entry (format "hbswwb0").

        h (16-bit, ignored), b (8-bit, ignored), s (name), w (size), w (date), b (is_dir), 0
        """
        if len(buffer) < 3 or buffer[0] != 0x10:
            return None

        ptr = 3  # skip 'h' (2 bytes) + 'b' (1 byte)

        name_end = buffer[ptr:].find(b'\x00')
        if name_end < 0:
            return None
        name = buffer[ptr:ptr + name_end].decode('utf-8', errors='ignore')

        # 's' strings are zero-padded to a minimum of 8 bytes, plus terminator
        if name_end < 8:
            ptr += 8
        else:
            ptr += name_end
        ptr += 1

        if ptr + 9 > len(buffer):
            return None

        size = struct.unpack('>I', buffer[ptr:ptr + 4])[0]
        ptr += 4
        date = struct.unpack('>I', buffer[ptr:ptr + 4])[0]
        ptr += 4
        is_dir = buffer[ptr] == 1

        return FileInfo(name=name, size=size, date=date, is_dir=is_dir)

    @staticmethod
    def _encode_path_string(path: str) -> bytes:
        """Encode a path for string ('s') protocol fields."""
        path_str = path.encode('utf-8')
        path_len = len(path_str)
        cmd = bytearray()
        if path_len < 8:
            temp_buf = bytearray(9)
            temp_buf[:path_len] = path_str
            cmd.extend(temp_buf[:8])
            cmd.append(0)
        else:
            cmd.extend(path_str)
            cmd.append(0)
        return bytes(cmd)

    def attr(self, path: str) -> FileInfo:
        """Get file/directory attributes for a path."""
        self._prepare_filesystem_op()

        try:
            self._service_connect(SERVICE_DIRECTORY_LIST)

            cmd = bytearray(struct.pack('>H', 0x2001))
            cmd.extend(self._encode_path_string(path))
            cmd.append(0)
            self._data_write(bytes(cmd))

            buffer = self._data_read(254)
            if len(buffer) < 1 or buffer[0] != 0x20:
                raise NotFoundError("File or directory not found")
            if len(buffer) < 10:
                raise ProtocolError("Invalid attribute response")

            ptr = 1
            size = struct.unpack('>I', buffer[ptr:ptr + 4])[0]
            ptr += 4
            date = struct.unpack('>I', buffer[ptr:ptr + 4])[0]
            ptr += 4
            is_dir = buffer[ptr] == 1
            name = path.rsplit('/', 1)[-1]

            return FileInfo(name=name, size=size, date=date, is_dir=is_dir)
        finally:
            self._service_disconnect()

    def list_dir(self, path: str) -> List[FileInfo]:
        """List directory contents"""
        self._prepare_filesystem_op()

        try:
            self._service_connect(SERVICE_DIRECTORY_LIST)

            # DirEnumInit uses "bs0": the padded path includes its own
            # terminator, followed by a separate zero byte.
            self._data_write(bytes([DIR_CMD_BEGIN]) + self._encode_path_string(path) + b'\0')
            response = self._data_read(2)
            if response == b'\xff\x0a':
                raise NotFoundError(f"Directory does not exist: {path}")
            if response == b'\xff\x0f':
                raise ProtocolError(f"Invalid directory path: {path}")
            if response != b'\xff\x00':
                status = response.hex(' ').upper() or 'empty reply'
                raise ProtocolError(f"Cannot start listing {path} ({status})")

            entries = []
            completed = False
            try:
                while True:
                    self._data_write(bytes([DIR_CMD_ENUM]))
                    buffer = self._data_read(self.packet_max_datasize())
                    if buffer == b'\xff\x11':
                        completed = True
                        break

                    entry = self._parse_dir_entry(buffer)
                    if entry is None:
                        status = buffer[:3].hex(' ').upper() or 'empty reply'
                        raise ProtocolError(f"Cannot read directory entry for {path} ({status})")
                    entries.append(entry)
            finally:
                # Always release the enumeration, even if reading an entry failed.
                try:
                    self._data_write(bytes([DIR_CMD_END]))
                    response = self._data_read(2)
                    if response != b'\xff\x00':
                        status = response.hex(' ').upper() or 'empty reply'
                        raise ProtocolError(f"Cannot finish listing {path} ({status})")
                except (NoDeviceError, ProtocolError) as error:
                    if completed:
                        raise
                    logger.debug("Could not end directory listing for %r: %s", path, error)

            return entries
        finally:
            self._service_disconnect()
    
    def read_file(self, path: str, progress_callback: Optional[Callable[[int], None]] = None) -> bytes:
        """Read file from calculator.

        - Service: 0x4060
        - Command: 0x0701 + path
        - Read response: h000000000w (result, zeros, data_len)
        - Send 0x04 to start transfer
        - Read data in chunks
        - Send 0xFF00 to finish
        """
        self._prepare_filesystem_op()

        try:
            self._service_connect(SERVICE_DIRECTORY_LIST)  # 0x4060 for file operations

            # Command 0x0701: Read file request
            # Format: "hs" = h (0x0701), s (path)
            cmd = bytearray(struct.pack('>H', 0x0701))
            cmd.extend(self._encode_path_string(path))
            self._data_write(bytes(cmd))

            # Read response: h000000000w (result, 9 zeros, data_len)
            # Format: h (2 bytes) + 000000000 (9 bytes) + w (4 bytes) = 15 bytes
            response = self._data_read(254)
            if len(response) >= 2 and struct.unpack('>H', response[0:2])[0] != 0x0301:
                result = struct.unpack('>H', response[0:2])[0]
                raise NotFoundError(f"File not found: result=0x{result:04x}")
            if len(response) < 15:
                raise ProtocolError(f"Invalid read response: got {len(response)} bytes, expected 15")

            # Check zeros (should be 9 bytes of zeros)
            if response[2:11] != b'\x00' * 9:
                raise ProtocolError("Invalid response format: zeros not found")

            # Get data length (32-bit, big-endian): the buffer is sized on it,
            # so files of any size can be read.
            data_len = struct.unpack('>I', response[11:15])[0]
            buffer = bytearray(data_len)

            # Send 0x04 to start transfer
            self._data_write(bytes([0x04]))

            # Read data chunks; each packet payload is 0x05 followed by file data
            total_read = 0

            while total_read < data_len:
                chunk = self._data_read(self.packet_max_datasize())
                if len(chunk) < 1 or chunk[0] != 0x05:
                    header = chunk[0] if chunk else None
                    raise ProtocolError(f"Unexpected chunk header: {header!r}, expected 0x05 "
                                        f"(read {total_read}/{data_len} bytes)")

                to_copy = min(len(chunk) - 1, data_len - total_read)
                buffer[total_read:total_read + to_copy] = chunk[1:1 + to_copy]
                total_read += to_copy

                if progress_callback:
                    progress_callback(total_read)

            # Acknowledge end of transfer
            self._data_write(struct.pack('>H', 0xFF00))
        finally:
            self._service_disconnect()

        # The calculator "reads" a folder as an empty file: report it instead
        # of returning empty data.
        if data_len == 0 and self.attr(path).is_dir:
            raise ProtocolError(f"{path} is a folder, not a file")
        return bytes(buffer)
    
    def write_file(self, path: str, data: bytes, progress_callback: Optional[Callable[[int], None]] = None):
        """Write file to calculator.

        - Service: 0x4060
        - Command: 0x0301 + path + size (hsw format)
        - Read response (should be 0x04)
        - Write data in chunks with 0x05 prefix
        - Read final response (should be 0xFF00)
        """
        self._prepare_filesystem_op()
        
        try:
            self._service_connect(SERVICE_DIRECTORY_LIST)  # 0x4060 for file operations
            
            # Command 0x0301: Write file request
            # Format: "hsw" = h (0x0301), s (path), w (size)
            data_size = len(data)
            cmd = bytearray(struct.pack('>H', 0x0301))
            cmd.extend(self._encode_path_string(path))
            # 'w': 32-bit size (big-endian)
            cmd.extend(struct.pack('>I', data_size))

            self._data_write(bytes(cmd))

            # Read response (should be 0x04)
            response = self._data_read(254)
            logger.debug(f"Write response: {len(response)} bytes: {response.hex()[:32]}")
            if len(response) < 1:
                raise ProtocolError("No response to write request")
            if response[0] != 0x04:
                # Observed on real hardware: any name not ending in ".tns"
                # (even ".TNS") is refused with 0xff before any data is sent.
                raise WriteRejectedError(
                    f"The calculator rejected the file (0x{response[0]:02x}): only .tns "
                    f"files can be stored; check the file name and the free space")
            
            # Write data in chunks
            max_chunk = self.packet_max_datasize() - 1  # -1 for command byte
            written = 0
            
            while written < data_size:
                chunk_size = min(max_chunk, data_size - written)
                
                # Send chunk with 0x05 prefix
                chunk = bytearray([0x05])
                chunk.extend(data[written:written+chunk_size])
                self._data_write(bytes(chunk))
                
                written += chunk_size
                if progress_callback:
                    progress_callback(written)
            
            # Read final response (should be 0xFF00)
            response = self._data_read(254)
            if len(response) < 2:
                raise ProtocolError("No final response")
            
            result = struct.unpack('>H', response[0:2])[0]
            if result == 0xFF09:
                # Observed on real hardware when the parent folder is missing
                raise NotFoundError(f"Destination folder does not exist: "
                                    f"{path.rsplit('/', 1)[0] or '/'}")
            if result != 0xFF00:
                raise ProtocolError(f"Write failed: 0x{result:04x}")
        finally:
            self._service_disconnect()
    
    def delete_file(self, path: str):
        """Delete a file.

        - Service: 0x4060
        - Command: 0x0901 + path (hs0 format)
        - Read response: h (result, should be 0xFF00)
        """
        self._prepare_filesystem_op()
        
        try:
            self._service_connect(SERVICE_DIRECTORY_LIST)  # 0x4060 for file operations
            
            # Command 0x0901: Delete file request
            # Format: "hs0" = h (0x0901), s (path), 0 (zero byte)
            cmd = bytearray(struct.pack('>H', 0x0901))
            cmd.extend(self._encode_path_string(path))
            cmd.append(0)

            self._data_write(bytes(cmd))

            # Read response (should be 0xFF00)
            response = self._data_read(254)
            if len(response) < 2:
                raise ProtocolError("No response to delete request")

            result = struct.unpack('>H', response[0:2])[0]
            if result != 0xFF00:
                if result == 0xFF0A:
                    raise NotFoundError(f"File not found: 0x{result:04x}")
                if result == 0xFF0C:
                    # Observed on real hardware when path is a folder
                    raise ProtocolError(f"{path} is a folder, not a file")
                raise ProtocolError(f"Delete failed: 0x{result:04x}")
        finally:
            self._service_disconnect()
    
    def delete_dir(self, path: str):
        """Delete a directory.

        - Service: 0x4060
        - Command: 0x0B03 + path (hs format)
        - Read response: h (result, should be 0xFF00)
        """
        self._prepare_filesystem_op()
        
        try:
            self._service_connect(SERVICE_DIRECTORY_LIST)  # 0x4060 for file operations
            
            # Command 0x0B03: Delete directory request
            # Format: "hs" = h (0x0B03), s (path)
            cmd = bytearray(struct.pack('>H', 0x0B03))
            cmd.extend(self._encode_path_string(path))

            self._data_write(bytes(cmd))

            # Read response (should be 0xFF00)
            response = self._data_read(254)
            if len(response) < 2:
                raise ProtocolError("No response to delete directory request")

            result = struct.unpack('>H', response[0:2])[0]
            if result == 0xFF00:
                pass
            elif result == 0xFF0A:
                raise NotFoundError("Directory not found (0xFF0A)")
            elif result == 0xFF0E:
                raise ProtocolError("Directory not empty (0xFF0E)")
            else:
                raise ProtocolError(f"Delete directory failed: 0x{result:04x}")
        finally:
            self._service_disconnect()
    
    def create_dir(self, path: str):
        """Create a directory.

        - Service: 0x4060
        - Command: 0x0A03 + path (hs format)
        - Read response: h (result, should be 0xFF00)
        """
        self._prepare_filesystem_op()
        
        try:
            self._service_connect(SERVICE_DIRECTORY_LIST)  # 0x4060 for file operations
            
            # Command 0x0A03: Create directory request
            # Format: "hs" = h (0x0A03), s (path)
            cmd = bytearray(struct.pack('>H', 0x0A03))
            cmd.extend(self._encode_path_string(path))

            self._data_write(bytes(cmd))
            
            # Read response (should be 0xFF00)
            response = self._data_read(254)
            if len(response) < 2:
                raise ProtocolError("No response to create directory request")
            
            result = struct.unpack('>H', response[0:2])[0]
            if result == 0xFF12:
                raise ProtocolError(f"An item named {path} already exists")
            if result == 0xFF14:
                # Observed on real hardware: at most 10 nested folders
                raise ProtocolError(f"Cannot create {path}: too many nested folders "
                                    f"(the calculator allows at most 10 levels)")
            if result != 0xFF00:
                raise ProtocolError(f"Cannot create folder {path}: 0x{result:04x}")
        finally:
            self._service_disconnect()
    
    def move_file(self, src: str, dest: str):
        """Move/rename a file or directory.

        - Service: 0x4060
        - Command: 0x2101 + src_path + dest_path + zero (hss0 format)
        - Read response: h (result, should be 0xFF00)
        """
        self._prepare_filesystem_op()
        
        try:
            self._service_connect(SERVICE_DIRECTORY_LIST)
            
            cmd = bytearray(struct.pack('>H', 0x2101))
            cmd.extend(self._encode_path_string(src))
            cmd.extend(self._encode_path_string(dest))
            cmd.append(0)
            
            self._data_write(bytes(cmd))
            
            response = self._data_read(254)
            if len(response) < 2:
                raise ProtocolError("No response to move request")
            
            result = struct.unpack('>H', response[0:2])[0]
            if result != 0xFF00:
                raise ProtocolError(f"Move failed: 0x{result:04x}")
        finally:
            self._service_disconnect()
    
    def copy_file(self, src: str, dest: str):
        """Copy a file.

        - Service: 0x4060
        - Command: 0x0C01 + src_path + dest_path + zero (hss0 format)
        - Read response: h (result, should be 0xFF00)
        """
        self._prepare_filesystem_op()
        
        try:
            self._service_connect(SERVICE_DIRECTORY_LIST)
            
            cmd = bytearray(struct.pack('>H', 0x0C01))
            cmd.extend(self._encode_path_string(src))
            cmd.extend(self._encode_path_string(dest))
            cmd.append(0)
            
            self._data_write(bytes(cmd))
            
            response = self._data_read(254)
            if len(response) < 2:
                raise ProtocolError("No response to copy request")
            
            result = struct.unpack('>H', response[0:2])[0]
            if result != 0xFF00:
                raise ProtocolError(f"Copy failed: 0x{result:04x}")
        finally:
            self._service_disconnect()
    
    def send_os(self, data: bytes, progress_callback: Optional[Callable[[int], None]] = None):
        """Send OS update"""
        # TODO: Implement OS upload
        raise NotImplementedError("OS upload not yet implemented")
    
    def packet_max_datasize(self) -> int:
        """Get maximum data size for packets"""
        return 1440 if self.is_cx2 else 254
    
    def close(self):
        """Close the handle and release resources"""
        try:
            if self.handle:
                try:
                    usb.util.release_interface(self.device, self.INTERFACE)
                except:
                    pass
                try:
                    # Also close the libusb handle (it is reopened on demand)
                    usb.util.dispose_resources(self.device)
                except:
                    pass
            self.handle = None
            self._initialized = False
            self.connected = False
            self.host_sid = HOST_SID_INIT
            self.device_sid = DEVICE_SID_INIT
            self.seq = 1
            self._rx_queue.clear()
            self._nnse_seq = 0
            self._nnse_buffer.clear()
            self._nnse_short_read = False
        except:
            pass

