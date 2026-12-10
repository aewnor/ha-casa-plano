"""Generates examples/living_room.png, a sample floor plan you can upload to the Casa plano panel."""
from PIL import Image, ImageDraw, ImageFont

W, H = 1600, 1000
im = Image.new("RGB", (W, H), (248, 247, 242))
d = ImageDraw.Draw(im)
try:
    f = ImageFont.truetype("custom_components/casa_plano/DejaVuSans.ttf", 30)
    fs = ImageFont.truetype("custom_components/casa_plano/DejaVuSans.ttf", 22)
except OSError:
    f = fs = ImageFont.load_default(size=26)
WALL = (60, 66, 78)
# outer walls and partitions
d.rectangle([60, 60, 1540, 940], outline=WALL, width=16)
d.line([(900, 60), (900, 560)], fill=WALL, width=12)
d.line([(900, 560), (1540, 560)], fill=WALL, width=12)
d.line([(60, 620), (560, 620)], fill=WALL, width=12)
# door gaps (paper colour) and window marks
for box in ([880, 300, 920, 400], [560, 595, 640, 645], [1100, 548, 1230, 572]):
    d.rectangle(box, fill=(248, 247, 242))
for box in ([300, 52, 600, 68], [1100, 52, 1400, 68], [52, 760, 68, 880], [1532, 700, 1548, 860]):
    d.rectangle(box, fill=(150, 205, 235))
# furniture
d.rounded_rectangle([140, 140, 520, 280], radius=18, fill=(205, 196, 180), outline=WALL, width=3)   # sofa
d.rounded_rectangle([200, 330, 460, 440], radius=10, fill=(222, 212, 192), outline=WALL, width=3)   # coffee table
d.rectangle([140, 80, 520, 100], fill=(60, 66, 78))                                                  # TV unit
d.ellipse([560, 700, 780, 900], fill=(222, 212, 192), outline=WALL, width=3)                         # dining table
d.rounded_rectangle([1000, 120, 1460, 400], radius=14, fill=(205, 196, 180), outline=WALL, width=3)  # bed
d.rectangle([1100, 700, 1500, 900], fill=(215, 220, 224), outline=WALL, width=3)                     # kitchen counter
for text, xy in (("Living room", (140, 520)), ("Bedroom", (960, 440)), ("Kitchen", (1100, 640)), ("Hall", (110, 660)), ("Dining", (600, 650))):
    d.text(xy, text, fill=(110, 116, 128), font=f)
d.text((1330, 958), "example plan", fill=(150, 150, 150), font=fs)
im.save("examples/living_room.png", optimize=True)
