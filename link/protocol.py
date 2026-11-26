"""
TI-Nspire USB protocol implementation.
"""
import struct
import time
import logging
from typing import Optional, List, Dict, Callable, Tuple
from dataclasses import dataclass
from enum import IntEnum

import usb.core
import usb.util

from .screenshot import encode_png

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
            # fulldata = bigdatasize (4 bytes) + bigdata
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
                    if e.errno != 16:  # 16 = already configured
                        raise
                
                # Claim interface
                try:
                    usb.util.claim_interface(self.device, self.INTERFACE)
                except usb.core.USBError as e:
                    if e.errno == 16:  # Resource busy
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
            if e.errno == 19:
                raise NoDeviceError("Device disconnected")
            elif e.errno == 110:
                raise ProtocolError("Operation timed out")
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
            if e.errno == 19:
                raise NoDeviceError("Device disconnected")
            elif e.errno == 110:
                raise ProtocolError("Operation timed out")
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
        pkt = Packet()
        pkt.set_data(data)
        self._packet_send(pkt)
    
    def _data_read(self, maxlen: int) -> bytes:
        """Read data from current service"""
        pkt = self._packet_recv()
        data_size = pkt.data_size if pkt.data_size != 0xFF else pkt.bigdatasize
        return bytes(pkt.data[:min(data_size, maxlen)])
    
    def _data_read_continuous(self, total_len: int, buffer: bytearray, progress_callback=None) -> int:
        """Read continuous data stream from current service
        
        This is used for reading large files where data comes in multiple packets.
        Each packet is automatically ACKed by _packet_recv, so we just need to
        keep reading until we have all the data.
        """
        total_read = 0
        ptr = 0
        
        while total_read < total_len:
            remaining = total_len - total_read
            # Read one packet at a time
            pkt = self._packet_recv()
            data_size = pkt.data_size if pkt.data_size != 0xFF else pkt.bigdatasize
            
            # Copy data to buffer
            to_copy = min(data_size, remaining, len(buffer) - ptr)
            if to_copy > 0:
                buffer[ptr:ptr+to_copy] = pkt.data[:to_copy]
                ptr += to_copy
                total_read += to_copy
            
            if progress_callback:
                progress_callback(total_read)
            
            # If we got less data than the packet size, we might be done
            if data_size < pkt.data_size or total_read >= total_len:
                break
        
        return total_read
    
    def info(self) -> Info:
        """Get calculator information"""
        self._initialize()
        
        # Make sure we're not already connected
        if self.connected:
            self._service_disconnect()
        
        try:
            self._service_connect(SERVICE_DEVICE_INFO)
            
            # Command 0x01: Get device info
            self._data_write(bytes([DEVINFO_CMD_NAME]))
            buffer = self._data_read(253)
            
            # Parse device info (shift up one byte to align)
            if len(buffer) < 2:
                raise ProtocolError("Invalid device info response")
            
            # Parse structure deviceinfo_01 (packed struct)
            # Skip first byte, then parse the structure
            devinfo_data = buffer[1:] if len(buffer) > 1 else buffer
            
            # Structure layout (packed):
            # uint64_t flash_free, flash_total;  (8 bytes each, little-endian)
            # uint64_t ram_free, ram_total;      (8 bytes each, little-endian)
            # uint8_t batt_lvl;
            # uint8_t __padding;
            # uint8_t is_charging;
            # uint8_t clock_speed;
            # uint8_t p_version[4];
            # uint8_t boot1_version[4];
            # uint8_t boot2_version[4];
            # uint32_t h_version;
            # uint16_t run_level;
            # uint16_t lcd_x, lcd_y, lcd_width, lcd_height;
            # uint8_t lcd_bbp;
            # uint8_t lcd_sample_mode;
            # uint8_t device;
            # uint8_t electronic_id[17];
            # uint8_t full_electronic_id[27];
            
            if len(devinfo_data) < 8 * 4:  # At least 4 uint64_t
                raise ProtocolError("Device info response too short")
            
            offset = 0
            # Parse uint64_t fields (big-endian, network byte order)
            flash_free = struct.unpack('>Q', devinfo_data[offset:offset+8])[0]
            offset += 8
            flash_total = struct.unpack('>Q', devinfo_data[offset:offset+8])[0]
            offset += 8
            ram_free = struct.unpack('>Q', devinfo_data[offset:offset+8])[0]
            offset += 8
            ram_total = struct.unpack('>Q', devinfo_data[offset:offset+8])[0]
            offset += 8
            
            # Parse other fields if available
            if len(devinfo_data) > offset + 1:
                batt_lvl = devinfo_data[offset]
                offset += 1
            else:
                batt_lvl = 0
            
            if len(devinfo_data) > offset + 1:
                offset += 1  # __padding
                is_charging = devinfo_data[offset]
                offset += 1
            else:
                is_charging = 0
            
            if len(devinfo_data) > offset:
                clock_speed = devinfo_data[offset]
                offset += 1
            else:
                clock_speed = 132
            
            # Parse versions
            if len(devinfo_data) > offset + 12:
                p_version = devinfo_data[offset:offset+4]
                offset += 4
                boot1_version = devinfo_data[offset:offset+4]
                offset += 4
                boot2_version = devinfo_data[offset:offset+4]
                offset += 4
            else:
                p_version = [4, 5, 0, 0]
                boot1_version = [3, 0, 0, 0]
                boot2_version = [3, 2, 4, 0]
            
            # Parse LCD info
            if len(devinfo_data) > offset + 10:
                h_version = struct.unpack('<I', devinfo_data[offset:offset+4])[0]
                offset += 4
                run_level = struct.unpack('<H', devinfo_data[offset:offset+2])[0]
                offset += 2
                lcd_x = struct.unpack('<H', devinfo_data[offset:offset+2])[0]
                offset += 2
                lcd_y = struct.unpack('<H', devinfo_data[offset:offset+2])[0]
                offset += 2
                lcd_width = struct.unpack('<H', devinfo_data[offset:offset+2])[0]
                offset += 2
                lcd_height = struct.unpack('<H', devinfo_data[offset:offset+2])[0]
                offset += 2
                lcd_bbp = devinfo_data[offset] if offset < len(devinfo_data) else 16
                offset += 1
                lcd_sample_mode = devinfo_data[offset] if offset < len(devinfo_data) else 0
                offset += 1
                device = devinfo_data[offset] if offset < len(devinfo_data) else 0
            else:
                lcd_width = 320
                lcd_height = 240
                lcd_bbp = 16
                lcd_sample_mode = 0
                device = 0
                run_level = 0
            
            # Parse battery status
            battery_str = "Ok"
            if batt_lvl == 0:
                battery_str = "Powered"
            elif batt_lvl < 20:
                battery_str = "Low"
            elif batt_lvl < 50:
                battery_str = "Ok"
            else:
                battery_str = "Ok"
            
            # Command 0x02: Get device name
            self._data_write(bytes([DEVINFO_CMD_DEVNAME]))
            name_buffer = self._data_read(253)
            
            # Parse name (null-terminated string after first byte)
            name = "TI-Nspire"
            if len(name_buffer) > 1:
                try:
                    name_end = name_buffer[1:].find(b'\x00')
                    if name_end > 0:
                        name = name_buffer[1:name_end+1].decode('utf-8', errors='ignore')
                except:
                    pass
            
            # Command 0x03: Get extensions
            self._data_write(bytes([DEVINFO_CMD_EXTENSIONS]))
            ext_buffer = self._data_read(253)
            
            # Parse extensions
            os_ext = ".tcc"
            file_ext = ".tns"
            if len(ext_buffer) > 1:
                try:
                    # Format: byte, os_ext (null-term), file_ext (null-term)
                    os_start = 1
                    os_end = ext_buffer[os_start:].find(b'\x00')
                    if os_end > 0:
                        os_ext = ext_buffer[os_start:os_start+os_end].decode('utf-8', errors='ignore')
                    file_start = os_start + os_end + 1
                    file_end = ext_buffer[file_start:].find(b'\x00')
                    if file_end > 0:
                        file_ext = ext_buffer[file_start:file_start+file_end].decode('utf-8', errors='ignore')
                except:
                    pass
            
            # Parse electronic ID if available
            electronic_id = "Unknown"
            if len(devinfo_data) > offset + 17:
                try:
                    eid_end = devinfo_data[offset:offset+17].find(b'\x00')
                    if eid_end > 0:
                        electronic_id = devinfo_data[offset:offset+eid_end].decode('utf-8', errors='ignore')
                    else:
                        electronic_id = devinfo_data[offset:offset+17].decode('utf-8', errors='ignore')
                except:
                    pass
            
            # Map run_level
            run_level_str = "Os"
            if run_level == 0:
                run_level_str = "Os"
            elif run_level == 1:
                run_level_str = "Diags"
            else:
                run_level_str = f"Unknown({run_level})"
            
            # Map hw_type
            hw_type_map = {
                0: "NonCas",
                1: "Cas",
                2: "NonCasCx",
                3: "CasCx",
                4: "NonCasCx2",
                5: "CasCx2"
            }
            hw_type = hw_type_map.get(device, f"Unknown({device})")
            
            # Parse version build numbers: build = version[2]<<8 | version[3]
            os_build = (p_version[2] << 8) | p_version[3] if len(p_version) > 3 else 0
            boot1_build = (boot1_version[2] << 8) | boot1_version[3] if len(boot1_version) > 3 else 0
            boot2_build = (boot2_version[2] << 8) | boot2_version[3] if len(boot2_version) > 3 else 0
            
            # Return parsed info
            return Info(
                name=name,
                id=electronic_id,
                version=Version(p_version[0], p_version[1], 0, os_build),
                boot1_version=Version(boot1_version[0], boot1_version[1], 0, boot1_build),
                boot2_version=Version(boot2_version[0], boot2_version[1], 0, boot2_build),
                hw_type=hw_type,
                clock_speed=clock_speed,
                lcd=LCD(lcd_width, lcd_height, lcd_bbp, lcd_sample_mode),
                os_extension=os_ext,
                file_extension=file_ext,
                total_storage=flash_total,
                free_storage=flash_free,
                total_ram=ram_total,
                free_ram=ram_free,
                run_level=run_level_str,
                battery=battery_str,
                is_charging=bool(is_charging)
            )
        finally:
            self._service_disconnect()
    
    def capture_screenshot(self) -> bytes:
        """Capture the current calculator screen and return a PNG."""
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
            return encode_png(width, height, bpp, compressed)
        except ValueError as error:
            raise ProtocolError(str(error)) from error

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
                raise ProtocolError("File or directory not found")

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
                raise ProtocolError(f"Directory does not exist: {path}")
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
    
    def read_file(self, path: str, buffer: bytearray, progress_callback: Optional[Callable[[int], None]] = None) -> int:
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
            path_str = path.encode('utf-8')
            path_len = len(path_str)
            
            cmd = bytearray()
            cmd.extend(struct.pack('>H', 0x0701))  # Big-endian 16-bit
            
            # 's': string with padding to 8 bytes if shorter
            # Initialize 9 bytes to zero, copy string, then:
            #   if < 8: skip to byte 8 and add null = 9 bytes total
            #   if >= 8: skip to end of string and add null = strl + 1 bytes
            temp_buf = bytearray(9)  # Initialize to zeros
            temp_buf[:path_len] = path_str  # Copy string
            
            if path_len < 8:
                # Use first 8 bytes, then add null at position 8
                cmd.extend(temp_buf[:8])
                cmd.append(0)  # null at position 8 (total 9 bytes)
            else:
                # Use full string + null
                cmd.extend(path_str)
                cmd.append(0)  # null terminator
            
            self._data_write(bytes(cmd))
            
            # Read response: h000000000w (result, 9 zeros, data_len)
            # Format: h (2 bytes) + 000000000 (9 bytes) + w (4 bytes) = 15 bytes
            response = self._data_read(254)
            if len(response) < 15:
                raise ProtocolError(f"Invalid read response: got {len(response)} bytes, expected 15")
            
            # Parse: h (result), 000000000 (9 zeros), w (data_len)
            result = struct.unpack('>H', response[0:2])[0]
            if result != 0x0301:
                raise ProtocolError(f"File not found: result=0x{result:04x}")
            
            # Check zeros (should be 9 bytes of zeros)
            if response[2:11] != b'\x00' * 9:
                raise ProtocolError("Invalid response format: zeros not found")
            
            # Get data length (32-bit, big-endian)
            data_len = struct.unpack('>I', response[11:15])[0]
            
            # Send 0x04 to start transfer
            self._data_write(bytes([0x04]))
            
            # Read data chunks; each packet payload is 0x05 followed by file data
            total_read = 0
            ptr = 0
            
            while total_read < data_len:
                chunk = self._data_read(self.packet_max_datasize())
                if len(chunk) < 1 or chunk[0] != 0x05:
                    header = chunk[0] if chunk else None
                    raise ProtocolError(f"Unexpected chunk header: {header!r}, expected 0x05 "
                                        f"(read {total_read}/{data_len} bytes)")
                
                actual_data = chunk[1:]
                to_copy = min(len(actual_data), data_len - total_read, len(buffer) - ptr)
                if to_copy > 0:
                    buffer[ptr:ptr+to_copy] = actual_data[:to_copy]
                    ptr += to_copy
                    total_read += to_copy
                
                if progress_callback:
                    progress_callback(total_read)
            
            # Acknowledge end of transfer
            self._data_write(struct.pack('>H', 0xFF00))
            
            return total_read
        finally:
            self._service_disconnect()
    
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
            path_str = path.encode('utf-8')
            path_len = len(path_str)
            data_size = len(data)
            
            cmd = bytearray()
            cmd.extend(struct.pack('>H', 0x0301))  # Big-endian 16-bit
            
            # 's': string with padding to 8 bytes if shorter
            # Initialize 9 bytes to zero, copy string, then:
            #   if < 8: skip to byte 8 and add null = 9 bytes total
            #   if >= 8: skip to end of string and add null = strl + 1 bytes
            temp_buf = bytearray(9)  # Initialize to zeros
            temp_buf[:path_len] = path_str  # Copy string
            
            if path_len < 8:
                # Use first 8 bytes, then add null at position 8
                cmd.extend(temp_buf[:8])
                cmd.append(0)  # null at position 8 (total 9 bytes)
            else:
                # Use full string + null
                cmd.extend(path_str)
                cmd.append(0)  # null terminator
            
            # 'w': 32-bit size (big-endian)
            cmd.extend(struct.pack('>I', data_size))
            
            self._data_write(bytes(cmd))
            
            # Read response (should be 0x04)
            response = self._data_read(254)
            logger.debug(f"Write response: {len(response)} bytes: {response.hex()[:32]}")
            if len(response) < 1:
                raise ProtocolError("No response to write request")
            if response[0] != 0x04:
                raise ProtocolError(f"Write request rejected: got 0x{response[0]:02x}, expected 0x04")
            
            # Write data in chunks
            max_chunk = self.packet_max_datasize() - 1  # -1 for command byte
            ptr = 0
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
            path_str = path.encode('utf-8')
            path_len = len(path_str)
            
            cmd = bytearray()
            cmd.extend(struct.pack('>H', 0x0901))  # Big-endian 16-bit
            
            # 's': string with padding
            temp_buf = bytearray(9)  # Initialize to zeros
            temp_buf[:path_len] = path_str  # Copy string
            
            if path_len < 8:
                # Use first 8 bytes, then add null at position 8
                cmd.extend(temp_buf[:8])
                cmd.append(0)  # null at position 8 (total 9 bytes)
            else:
                # Use full string + null
                cmd.extend(path_str)
                cmd.append(0)  # null terminator
            
            # '0': zero byte
            cmd.append(0)
            
            self._data_write(bytes(cmd))
            
            # Read response (should be 0xFF00)
            response = self._data_read(254)
            if len(response) < 2:
                raise ProtocolError("No response to delete request")
            
            result = struct.unpack('>H', response[0:2])[0]
            if result != 0xFF00:
                if result == 0xFF0A:
                    raise ProtocolError(f"File not found: 0x{result:04x}")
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
            path_str = path.encode('utf-8')
            path_len = len(path_str)
            
            cmd = bytearray()
            cmd.extend(struct.pack('>H', 0x0B03))  # Big-endian 16-bit
            
            # 's': string with padding
            temp_buf = bytearray(9)  # Initialize to zeros
            temp_buf[:path_len] = path_str  # Copy string
            
            if path_len < 8:
                # Use first 8 bytes, then add null at position 8
                cmd.extend(temp_buf[:8])
                cmd.append(0)  # null at position 8 (total 9 bytes)
            else:
                # Use full string + null
                cmd.extend(path_str)
                cmd.append(0)  # null terminator
            
            self._data_write(bytes(cmd))
            
            # Read response (should be 0xFF00)
            response = self._data_read(254)
            if len(response) < 2:
                raise ProtocolError("No response to delete directory request")
            
            result = struct.unpack('>H', response[0:2])[0]
            if result == 0xFF00:
                pass
            elif result == 0xFF0A:
                raise ProtocolError("Directory not found (0xFF0A)")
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
            path_str = path.encode('utf-8')
            path_len = len(path_str)
            
            cmd = bytearray()
            cmd.extend(struct.pack('>H', 0x0A03))  # Big-endian 16-bit
            
            # 's': string with padding
            temp_buf = bytearray(9)  # Initialize to zeros
            temp_buf[:path_len] = path_str  # Copy string
            
            if path_len < 8:
                # Use first 8 bytes, then add null at position 8
                cmd.extend(temp_buf[:8])
                cmd.append(0)  # null at position 8 (total 9 bytes)
            else:
                # Use full string + null
                cmd.extend(path_str)
                cmd.append(0)  # null terminator
            
            self._data_write(bytes(cmd))
            
            # Read response (should be 0xFF00)
            response = self._data_read(254)
            if len(response) < 2:
                raise ProtocolError("No response to create directory request")
            
            result = struct.unpack('>H', response[0:2])[0]
            if result != 0xFF00:
                raise ProtocolError(f"Directory already exists or cannot be created: 0x{result:04x}")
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
                raise ProtocolError(f"Move failed: 0x{result:04x} (source not found or destination already exists)")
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
                raise ProtocolError(f"Copy failed: 0x{result:04x} (source not found or destination already exists)")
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

