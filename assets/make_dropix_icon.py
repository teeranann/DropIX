"""
make_dropix_icon.py — draws the DropIX icon (17 Dec 2026) in Likit's icon language

A soft vertical gradient square (mint, so it never looks like DSA Camera's sky-blue lens), one bold navy glyph with a
white halo, and one gold dot. The glyph is a sessile drop on its baseline with the contact angle marked inside the
liquid at the right contact point; the gold dot is a small drop falling onto it.
Each size is drawn on its own (4x supersampled) so that 16 and 24 px stay clean: the angle mark is left out there.

Run:  python assets/make_dropix_icon.py   ->  assets/dropix.ico (16-256 px), dropix-icon-256.png, dropix-icon-1024.png

Copyright (c) 2026 Teeranan Nongnual. CC BY-NC 4.0 (the icon), PolyForm Noncommercial 1.0.0 (this script).
"""
import math
import os

from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
TOP, BOTTOM = (0xE6, 0xFB, 0xF0), (0x8E, 0xDC, 0xB8)       # mint wash, light at the top
NAVY = (0x1B, 0x2A, 0x4A, 255)
GOLD = (0xF5, 0xB9, 0x14, 255)
WHITE = (255, 255, 255, 255)


def draw(px):
    k = 4
    n = px * k
    small = px <= 24
    # the square: a vertical gradient with round corners
    grad = Image.new("RGB", (1, n))
    for y in range(n):
        t = y / (n - 1)
        grad.putpixel((0, y), tuple(int(round(a + (b - a) * t)) for a, b in zip(TOP, BOTTOM)))
    grad = grad.resize((n, n))
    sq = Image.new("L", (n, n), 0)
    ImageDraw.Draw(sq).rounded_rectangle((0, 0, n - 1, n - 1), radius=int(n * (0.16 if not small else 0.12)), fill=255)
    img = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    img.paste(grad, (0, 0), sq)

    # the glyph mask: a drop (circle cut by the baseline: contact angle ~120 deg) and the baseline
    glyph = Image.new("L", (n, n), 0)
    g = ImageDraw.Draw(glyph)
    r = n * (0.255 if not small else 0.30)
    cx = n * 0.47
    base_y = n * (0.70 if not small else 0.72)
    cy = base_y - r * math.cos(math.radians(60))           # baseline 0.5 r below the centre: theta = 120 deg
    g.ellipse((cx - r, cy - r, cx + r, cy + r), fill=255)
    g.rectangle((0, base_y, n, n), fill=0)
    lw = n * (0.06 if not small else 0.10)
    x0, x1 = n * (0.13 if not small else 0.08), n * (0.87 if not small else 0.92)
    g.rounded_rectangle((x0, base_y - lw * 0.15, x1, base_y + lw * 0.85), radius=lw / 2, fill=255)

    # the falling drop: the gold dot, upper right
    dr = n * (0.075 if not small else 0.11)
    dx, dy = n * (0.78 if not small else 0.79), n * (0.24 if not small else 0.22)

    # white halo around the glyph and the dot (Likit: a white outline with a soft glow)
    halo_w = max(2, int(n * (0.035 if not small else 0.05)))
    both = glyph.copy()
    ImageDraw.Draw(both).ellipse((dx - dr, dy - dr, dx + dr, dy + dr), fill=255)
    # grow the shape by about halo_w: blur, then keep everything the blur reached (fast at any size)
    halo = both.filter(ImageFilter.GaussianBlur(halo_w * 0.6)).point(lambda v: 255 if v > 8 else 0)
    if not small:
        glow = halo.filter(ImageFilter.GaussianBlur(n * 0.025)).point(lambda v: int(v * 0.55))
        img = Image.composite(Image.new("RGBA", (n, n), (255, 255, 255, 255)), img,
                              Image.composite(glow, Image.new("L", (n, n), 0), sq))
    img.paste(Image.new("RGBA", (n, n), WHITE), (0, 0), halo)
    img.paste(Image.new("RGBA", (n, n), NAVY), (0, 0), glyph)
    d = ImageDraw.Draw(img)
    d.ellipse((dx - dr, dy - dr, dx + dr, dy + dr), fill=GOLD)

    # the contact angle, inside the liquid at the right contact point (white arc), from 32 px up
    if px >= 32:
        px_c = cx + r * math.sin(math.radians(60))           # right contact point
        a = r * 0.40                                         # small: the end of the arc stays in the halo
        w = max(k, int(n * 0.028))
        # the angle inside the liquid runs from the baseline (pointing left, 180 deg) up to the tangent (60 deg)
        d.arc((px_c - a, base_y - a, px_c + a, base_y + a), start=180, end=300, fill=WHITE, width=w)
    img = img.resize((px, px), Image.LANCZOS)
    # keep the round corners clean after the resize
    m = sq.resize((px, px), Image.LANCZOS)
    img.putalpha(Image.composite(img.getchannel("A"), Image.new("L", (px, px), 0), m))
    return img


def main():
    sizes = (16, 20, 24, 32, 40, 48, 64, 128, 256)
    imgs = {s: draw(s) for s in sizes}
    imgs[256].save(os.path.join(HERE, "dropix-icon-256.png"))
    draw(1024).save(os.path.join(HERE, "dropix-icon-1024.png"))
    # BMP entries (not PNG): Tk's iconbitmap on Windows 7 reads those
    imgs[256].save(os.path.join(HERE, "dropix.ico"), sizes=[(s, s) for s in sizes],
                   append_images=[imgs[s] for s in sizes if s != 256], bitmap_format="bmp")
    print("written: dropix.ico, dropix-icon-256.png, dropix-icon-1024.png")


if __name__ == "__main__":
    main()
