"""Draw assets/icon.png, the application icon (256x256 PNG).

The icon is drawn from scratch with a few rectangles: a calculator with a blue
screen and a grid of keys. No existing image, logo, font or artwork is used or
copied, and it does not reproduce the look of any real calculator. It is part
of TI-Nspire Python Link and is released under the same licence (GPL-3.0).

Run with Pillow installed (pip install Pillow):  python assets/make_icon.py
"""
from pathlib import Path

from PIL import Image, ImageDraw

SIZE = 256

image = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
draw = ImageDraw.Draw(image)
draw.rounded_rectangle((28, 8, 228, 248), radius=28, fill=(38, 50, 66, 255))   # body
draw.rounded_rectangle((48, 32, 208, 128), radius=8, fill=(20, 24, 30, 255))   # bezel
draw.rectangle((54, 38, 202, 122), fill=(52, 152, 219, 255))                   # screen
draw.rectangle((54, 38, 202, 54), fill=(31, 97, 141, 255))                     # title bar
for row in range(4):                                                           # keys
    for col in range(5):
        x, y = 52 + col * 32, 142 + row * 24
        draw.rounded_rectangle((x, y, x + 24, y + 16), radius=4, fill=(189, 195, 199, 255))
image.save(Path(__file__).with_name("icon.png"), optimize=True)
