"""Render the original logo to a preview PNG and multi-resolution Windows ICO."""
from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent
S = 3
size = 512 * S
mask = Image.new('L', (size, size))
ImageDraw.Draw(mask).rounded_rectangle((20*S, 20*S, 492*S, 492*S), radius=112*S, fill=255)
tile = Image.new('RGBA', (size, size))
pixels = tile.load()
for y in range(size):
    for x in range(size):
        t = max(0., min(1., (x + y - 40*S) / (944*S)))
        pixels[x, y] = (round(33 + (8-33)*t), round(173+(116-173)*t), round(122+(87-122)*t), 255)
tile.putalpha(mask)
d = ImageDraw.Draw(tile)
# Chat card and tail form one continuous white silhouette.
d.rounded_rectangle((90*S, 127*S, 386*S, 316*S), radius=42*S, fill='#f5fffa')
d.polygon([(157*S, 292*S), (157*S, 370*S), (228*S, 311*S)], fill='#f5fffa')
d.rounded_rectangle((139*S, 178*S, 309*S, 197*S), radius=9*S, fill='#178b67')
d.rounded_rectangle((139*S, 222*S, 256*S, 241*S), radius=9*S, fill='#178b67')
# Contrasting circular export badge remains legible at small sizes.
d.ellipse((260*S, 253*S, 440*S, 433*S), fill='#d9f8e9')
d.ellipse((269*S, 262*S, 431*S, 424*S), fill='#064d3e')
white = '#ffffff'
width = 18*S
def roundline(points):
    d.line([(int(x*S), int(y*S)) for x,y in points], fill=white, width=width, joint='curve')
    for x,y in (points[0], points[-1]):
        d.ellipse(((x-9)*S,(y-9)*S,(x+9)*S,(y+9)*S), fill=white)
roundline([(350,287),(350,377)])
roundline([(314,343),(350,379),(386,343)])
roundline([(320,401),(380,401)])
out = tile.resize((512, 512), Image.Resampling.LANCZOS)
out.save(ROOT / 'logo.png')
out.save(ROOT / 'wechat-export.ico', format='ICO', sizes=[(n,n) for n in (16,24,32,48,64,128,256)])
