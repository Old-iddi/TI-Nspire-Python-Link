"""Decode TI-Nspire screen captures and convert them to image files.

The calculator sends the screen as RLE-compressed 16-bit RGB565 (color
models) or 4-bit grayscale (monochrome models) pixels.  ``decode_screen``
turns them into a ``Screen`` holding 8-bit RGB pixels, which can then be
encoded as PNG (standard library only), JPEG (needs Pillow) or PPM (read
natively by Tk, used for the live view).
"""

import io
import struct
import zlib
from dataclasses import dataclass

# Image formats offered to the user and their file extensions
FORMAT_PNG = 'png'
FORMAT_JPEG = 'jpg'
IMAGE_FORMATS = (FORMAT_JPEG, FORMAT_PNG)
IMAGE_EXTENSIONS = {FORMAT_PNG: '.png', FORMAT_JPEG: '.jpg'}

DEFAULT_JPEG_QUALITY = 80
DEFAULT_PNG_COMPRESSION = 6


def _decode_rle(data: bytes, group_size: int, expected_size: int) -> bytes:
    pixels = bytearray()
    offset = 0
    while offset < len(data):
        control = data[offset]
        offset += 1
        literal = control >= 128
        count = 257 - control if literal else control + 1
        block_size = count * group_size if literal else group_size
        if offset + block_size > len(data) or len(pixels) + count * group_size > expected_size:
            raise ValueError("Invalid screenshot RLE block")
        block = data[offset:offset + block_size]
        pixels.extend(block if literal else block * count)
        offset += block_size
    if len(pixels) != expected_size:
        raise ValueError("Incomplete screenshot pixel data")
    return bytes(pixels)


def _rgb565_table():
    table = []
    for pixel in range(65536):
        red = (pixel >> 11) & 31
        green = (pixel >> 5) & 63
        blue = pixel & 31
        table.append(bytes((red * 255 // 31, green * 255 // 63, blue * 255 // 31)))
    return table


_RGB565 = None  # built on first use (65536 entries)
_GRAY4 = [bytes(((pair >> 4) * 17,) * 3 + ((pair & 15) * 17,) * 3) for pair in range(256)]


def _png_chunk(kind: bytes, data: bytes) -> bytes:
    return (struct.pack('>I', len(data)) + kind + data
            + struct.pack('>I', zlib.crc32(kind + data)))


@dataclass(frozen=True)
class Screen:
    """A decoded calculator screen: width × height pixels, 3 bytes (RGB) each."""
    width: int
    height: int
    rgb: bytes

    def to_png(self, compression: int = DEFAULT_PNG_COMPRESSION) -> bytes:
        """Encode as PNG; compression is the zlib level, 0 (none) to 9 (max)."""
        if not 0 <= compression <= 9:
            raise ValueError(f"PNG compression must be 0-9, not {compression}")
        row = self.width * 3
        scanlines = b''.join(b'\0' + self.rgb[start:start + row]
                             for start in range(0, len(self.rgb), row))
        header = struct.pack('>IIBBBBB', self.width, self.height, 8, 2, 0, 0, 0)
        return (b'\x89PNG\r\n\x1a\n' + _png_chunk(b'IHDR', header)
                + _png_chunk(b'IDAT', zlib.compress(scanlines, compression))
                + _png_chunk(b'IEND', b''))

    def to_jpeg(self, quality: int = DEFAULT_JPEG_QUALITY) -> bytes:
        """Encode as JPEG; quality goes from 1 (smallest) to 100 (best).

        Raises RuntimeError when Pillow is not installed.
        """
        if not 1 <= quality <= 100:
            raise ValueError(f"JPEG quality must be 1-100, not {quality}")
        try:
            from PIL import Image
        except ImportError as error:
            raise RuntimeError("Saving JPG images needs the Pillow library "
                               "(pip install Pillow)") from error
        image = Image.frombytes('RGB', (self.width, self.height), self.rgb)
        output = io.BytesIO()
        image.save(output, 'JPEG', quality=quality, optimize=True)
        return output.getvalue()

    def to_ppm(self) -> bytes:
        """Encode as binary PPM, which Tk can show without extra libraries."""
        return b'P6\n%d %d\n255\n' % (self.width, self.height) + self.rgb

    def encode(self, image_format: str, jpeg_quality: int = DEFAULT_JPEG_QUALITY,
               png_compression: int = DEFAULT_PNG_COMPRESSION) -> bytes:
        """Encode in one of IMAGE_FORMATS."""
        if image_format == FORMAT_JPEG:
            return self.to_jpeg(jpeg_quality)
        if image_format == FORMAT_PNG:
            return self.to_png(png_compression)
        raise ValueError(f"Unknown image format: {image_format!r}")


def decode_screen(width: int, height: int, bpp: int, compressed: bytes) -> Screen:
    """Decode packed grayscale (4 bpp) or RGB565 (16 bpp) screen data."""
    global _RGB565
    if bpp not in (4, 16):
        raise ValueError(f"Unsupported screenshot pixel depth: {bpp}")
    packed = _decode_rle(compressed, bpp // 4, width * height * bpp // 8)
    if bpp == 16:
        if _RGB565 is None:
            _RGB565 = _rgb565_table()
        table = _RGB565
        count = len(packed) // 2
        rgb = b''.join([table[p] for p in struct.unpack(f'<{count}H', packed)])
    else:
        rgb = b''.join([_GRAY4[pair] for pair in packed])
    return Screen(width, height, rgb)


def encode_png(width: int, height: int, bpp: int, compressed: bytes) -> bytes:
    """Decode packed grayscale or RGB565 screen data and return PNG bytes."""
    return decode_screen(width, height, bpp, compressed).to_png()


def has_jpeg_support() -> bool:
    """True when Pillow is installed, so screenshots can be saved as JPG."""
    try:
        import PIL.Image  # noqa: F401
    except ImportError:
        return False
    return True
