#!/usr/bin/env python3
"""Draw Katha's app icon (a lit diya on a deep red night) at 1024px and save the PNG sizes."""
import math, os
from PIL import Image, ImageDraw, ImageFilter
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
N = 1024
img = Image.new('RGB', (N, N))
px = img.load()
for y in range(N):
    for x in range(N):
        d = math.hypot(x - N/2, y - N*0.46) / (N*0.72)
        t = min(1, d)
        c0, c1 = (122, 34, 22), (28, 10, 16)
        px[x, y] = tuple(int(c0[i] + (c1[i]-c0[i]) * t**0.9) for i in range(3))
# glow behind the flame
glow = Image.new('L', (N, N), 0)
ImageDraw.Draw(glow).ellipse([N/2-230, 250, N/2+230, 710], fill=150)
glow = glow.filter(ImageFilter.GaussianBlur(90))
img = Image.composite(Image.new('RGB', (N, N), (255, 176, 64)), img, glow)
d = ImageDraw.Draw(img)
# faint gold ring
d.ellipse([132, 132, N-132, N-132], outline=(201, 150, 62), width=6)
# bowl of the diya: lower half-ellipse with a spout
cx, cy, rx, ry = N/2, 640, 250, 150
bowl = [(cx + rx*math.cos(a), cy + ry*math.sin(a)) for a in [i*math.pi/120 for i in range(0, 121)]]
d.polygon(bowl, fill=(214, 150, 52))
shade = [(cx + rx*0.92*math.cos(a), cy + 8 + ry*0.86*math.sin(a)) for a in [i*math.pi/120 for i in range(10, 111)]]
d.line(shade, fill=(176, 108, 30), width=10)
d.ellipse([cx-rx, cy-42, cx+rx, cy+42], fill=(240, 190, 90))
d.ellipse([cx-rx+26, cy-26, cx+rx-26, cy+26], fill=(92, 40, 14))
# wick
d.rounded_rectangle([cx-9, cy-60, cx+9, cy-6], radius=8, fill=(60, 30, 12))
# flame: teardrop
def drop(cx, base, w, h):
    pts = []
    for i in range(200):
        t = i / 199 * 2*math.pi
        x = w * math.sin(t) * abs(math.cos(t/2))**1.6
        y = -h * (1 - math.cos(t)) / 2
        pts.append((cx + x, base + y))
    return pts
d.polygon(drop(cx, cy-30, 150, 360), fill=(255, 168, 38))
d.polygon(drop(cx, cy-36, 100, 270), fill=(255, 214, 96))
d.polygon(drop(cx, cy-42, 52, 160), fill=(255, 247, 214))
for size, name in ((512, 'icon-512.png'), (192, 'icon-192.png'), (180, 'icon-180.png')):
    img.resize((size, size), Image.LANCZOS).save(os.path.join(ROOT, name), optimize=True)
print('icons written')
