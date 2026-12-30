"""Render self-authored technical test drawings; no model, CAD or external artwork.

Generation only requires Pillow. Tests consume frozen PNGs using the standard
library. The numeric reviewer protocol is frozen separately, never derived from
model output. Re-rendering does not update protocol hashes automatically.
"""
from pathlib import Path
import argparse
import hashlib
from PIL import Image, ImageDraw, ImageFont

INK = '#172331'
BLUE = '#2f5c91'
RED = '#c92c32'


def canvas(width=1800, height=1600):
    image = Image.new('RGB', (width, height), 'white')
    return image, ImageDraw.Draw(image)


def label(draw, xy, text, size=26, fill=INK):
    draw.text(xy, text, font=ImageFont.load_default(size=size), fill=fill)


def horizontal(draw, x1, x2, y, text):
    draw.line((x1, y, x2, y), fill=INK, width=2)
    for x, direction in [(x1, 1), (x2, -1)]:
        draw.line((x, y - 13, x, y + 13), fill=INK, width=2)
        draw.line((x, y, x + direction * 12, y - 5), fill=INK, width=2)
        draw.line((x, y, x + direction * 12, y + 5), fill=INK, width=2)
    label(draw, ((x1 + x2) / 2 - 35, y - 38), text)


def vertical(draw, x, y1, y2, text):
    draw.line((x, y1, x, y2), fill=INK, width=2)
    for y in (y1, y2):
        draw.line((x - 10, y, x + 10, y), fill=INK, width=2)
    label(draw, (x - 65, (y1 + y2) / 2 - 12), text)


def plate(variant='a', view='combined', marked=False):
    b = variant == 'b'
    length, depth = (40, 7) if b else (50, 5)
    width = 1800
    height = 1600 if view == 'combined' else 1100 if view == 'top' else 700
    image, draw = canvas(width, height)
    label(draw, (70, 35), 'MACHINED PLATE - ' + ('TOP + SECTION' if view == 'combined' else view.upper()), 36)
    label(draw, (70, 90), 'ALL DIMENSIONS IN MM. SHARP EDGES. ONE SOLID. NO EXTRA FEATURES.', 24)
    if view != 'section':
        left, top, scale = 180, 230, 8
        point = lambda x, y: (left + scale*x, top + scale*(80-y))
        x2, y2 = point(120, 0)
        draw.rectangle((left, top, x2, y2), outline=INK, width=4)
        start, end = point((120-length)/2, 50), point((120+length)/2, 30)
        draw.rectangle((*start, *end), outline=BLUE, width=4)
        for x in ((20, 60, 100) if b else (20, 100)):
            for y in (15, 65):
                px, py = point(x, y)
                draw.ellipse((px-24, py-24, px+24, py+24), outline=INK, width=3)
                draw.line((px-35, py, px+35, py), fill=BLUE, width=1)
                draw.line((px, py-35, px, py+35), fill=BLUE, width=1)
        horizontal(draw, left, x2, top-50, '120')
        vertical(draw, 110, top, y2, '80')
        label(draw, (left, y2+25), '(0,0)  X RIGHT / Y UP', 24)
        label(draw, (left, y2+65), 'SECTION A-A AT Y=40, LOOKING +Y', 24)
        draw.line((left-25, point(0, 40)[1], x2+25, point(0, 40)[1]), fill=BLUE, width=1)
        label(draw, (left-55, point(0, 40)[1]-15), 'A', 23)
        label(draw, (x2+35, point(0, 40)[1]-15), 'A', 23)
        notes = [('6' if b else '4')+'X D6 THRU',
                 'HOLE CENTERS FROM ORIGIN:',
                 'X = '+('20, 60, 100' if b else '20, 100'), 'Y = 15, 65',
                 'ALL X/Y COMBINATIONS', '',
                 'RECTANGULAR POCKET:', f'LENGTH X = {length}', 'WIDTH Y = 20',
                 'CENTER = (60,40)', 'OPEN FROM TOP (+Z)']
        for n, text in enumerate(notes):
            label(draw, (1230, 230+n*43), text, 24)
        if marked:
            px, py = point(20, 15)
            draw.rectangle((px-42, py-42, px+42, py+42), outline=RED, width=6)
            draw.line((px-42, py, px-120, py+110, px+180, py+110), fill=RED, width=4)
            label(draw, (px-100, py+120), 'SELECT THIS HOLE', 27, RED)
            label(draw, (70, 1490), 'RED BOX SELECTS TARGET. BLACK/BLUE DIMENSIONS DESCRIBE BASELINE.', 24, RED)
    if view != 'top':
        base_y = 1320 if view == 'combined' else 460
        left, scale = 180, 8
        top_y = base_y-12*12
        pocket_y = top_y+depth*12
        a = left+(120-length)/2*scale
        b_x = left+(120+length)/2*scale
        # Exact X/Z section at Y=40: pocket is open at the top, with solid floor.
        polygon = [(left,base_y),(left,top_y),(a,top_y),(a,pocket_y),
                   (b_x,pocket_y),(b_x,top_y),(left+960,top_y),(left+960,base_y)]
        draw.polygon(polygon, fill='#e5ebf1')
        draw.line(polygon+[polygon[0]], fill=INK, width=4)
        label(draw, (left, top_y-105), 'SECTION A-A: X RIGHT / Z UP', 28)
        vertical(draw, left-65, top_y, base_y, '12')
        horizontal(draw, a, b_x, top_y-40, str(length))
        label(draw, (1230, top_y+5), f'POCKET DEPTH = {depth}', 25)
        label(draw, (1230, top_y+55), f'SOLID FLOOR = {12-depth}', 25)
        label(draw, (left, base_y+35), 'BOTTOM: Z=0    TOP: Z=12', 24)
        label(draw, (left, base_y+78), 'SECTION DOES NOT CROSS HOLE ROWS.', 24)
    if view == 'top':
        label(draw, (70, 1035), 'Z DIMENSIONS ARE GIVEN ON THE SEPARATE SECTION SHEET.', 24)
    return image


def sketch():
    image, draw = canvas(1500, 850)
    label(draw, (70, 40), 'CONCEPT SKETCH - NO SCALE / NO DIMENSIONS', 34)
    base = [(250, 590), (960, 590), (1180, 370), (470, 370)]
    upright = [(470,370),(1180,370),(1180,170),(470,170)]
    draw.polygon(base, fill='#e5ebf1', outline=INK, width=4)
    draw.polygon(upright, fill='#d1dce8', outline=INK, width=4)
    for x in (560, 890):
        draw.ellipse((x-35, 465, x+35, 500), outline=INK, width=4)
    for x in (650, 1000):
        draw.ellipse((x-23, 245, x+23, 291), outline=INK, width=4)
    label(draw, (70, 735), 'INTERFACE DIMENSIONS ARE NOT PROVIDED. HIDDEN GEOMETRY IS NOT SHOWN.', 25)
    return image


def front():
    image, draw = canvas(1300, 850)
    label(draw, (70, 45), 'FRONT VIEW ONLY - NO SCALE', 35)
    draw.rounded_rectangle((220,180,1080,650), radius=35, fill='#e5ebf1', outline=INK, width=4)
    draw.rounded_rectangle((440,320,860,500), radius=20, fill='white', outline=INK, width=4)
    label(draw, (70, 735), 'REAR / INSIDE / DEPTH NOT SHOWN. THIS IS AN ILLUSTRATION, NOT A PHOTO.', 24)
    return image


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=Path(__file__).parent/'fixtures')
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    drawings = {'plate-a.png':plate(), 'plate-b.png':plate('b'), 'plate-top.png':plate(view='top'),
                'plate-section.png':plate(view='section'), 'plate-marked.png':plate(marked=True),
                'bracket-sketch.png':sketch(), 'front-only.png':front()}
    for name, image in drawings.items():
        path = args.out/name
        image.save(path, format='PNG', optimize=False)
        print(name, hashlib.sha256(path.read_bytes()).hexdigest())


if __name__ == '__main__':
    main()
