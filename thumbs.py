"""Cartoon thumbnails (3 variants for YouTube Test & compare), style found by competitor analysis:
2-3 huge words with thick outline, the company's store with a sad face, the real "killer" as a weight
crushing its roof, a "going out of business" sign, a shocked character pointing, red arrow.

python thumbs.py OUT_DIR --store "RED_LOBSTER" --color red --weight RENT --prop "plate n=14"
    --a "IT WASN'T|THE SHRIMP" --b "THE REAL|KILLER" --c "KILLED BY|RENT"
"""
import argparse
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

import toon

W, H = 1920, 1080
ANTON = str(Path(__file__).parent / "assets" / "fonts" / "Anton-Regular.ttf")


def sprite(spec, height):
    sp = toon.render_element_hi(spec)[0]
    sp = sp.crop(sp.getbbox())
    return sp.resize((int(sp.width * height / sp.height), height), Image.LANCZOS)


def background(kind):
    im = Image.new("RGB", (W, H), (250, 204, 60) if kind == "yellow" else (24, 28, 52))
    d = ImageDraw.Draw(im)
    if kind == "yellow":
        for k in range(-H, W, 120):
            d.polygon([(k, H), (k + 60, H), (k + 60 + H, 0), (k + H, 0)], fill=(244, 190, 40))
    else:
        for r in range(900, 0, -30):
            c = int(24 + (900 - r) / 900 * 60)
            d.ellipse((1340 - r, 640 - r * .7, 1340 + r, 640 + r * .7), fill=(c, c + 4, c + 30))
    return im


def arrow(d, p0, p1, w=34, c=(230, 35, 35)):
    d.line([p0, p1], fill=(20, 20, 20), width=w + 16)
    d.line([p0, p1], fill=c, width=w)
    a = math.atan2(p1[1] - p0[1], p1[0] - p0[0])

    def tri(L, s, e):
        return [(p1[0] + e * math.cos(a), p1[1] + e * math.sin(a)),
                (p1[0] - L * math.cos(a - s), p1[1] - L * math.sin(a - s)),
                (p1[0] - L * math.cos(a + s), p1[1] - L * math.sin(a + s))]
    d.polygon(tri(113, .52, 14), fill=(20, 20, 20))
    d.polygon(tri(95, .5, 0), fill=c)


def make(out, store_label, color, weight_label, prop, variants):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    store = sprite(f"store x=.5 s=1.6 face=sad c={color} label={store_label}", 540)
    store = store.resize((int(store.width * 1.1), int(store.height * 0.9)), Image.LANCZOS)
    weight = sprite(f"weight x=.5 s=1.5 label={weight_label}", 330).rotate(-12, expand=True, resample=Image.BICUBIC)
    char = sprite("char x=.5 s=1.7 e=shocked p=point shirt=teal look=1", 640)
    prop_im = sprite(f"{prop.split()[0]} x=.5 y=.8 s=1 " + " ".join(prop.split()[1:]), 170) if prop else None
    big = ImageFont.truetype(ANTON, 190)
    sign_font = ImageFont.truetype(ANTON, 66)
    ims = {}
    for name, (kind, l1, l2, c2) in variants.items():
        im = background(kind)
        d = ImageDraw.Draw(im)
        cx = 1360
        sx, sy = cx - store.width // 2, H - store.height - 20
        im.paste(store, (sx, sy), store)
        for tx in (sx + store.width * 0.43, sx + store.width * 0.585):   # tears
            ty = sy + store.height * 0.50
            d.ellipse((tx - 14, ty, tx + 14, ty + 40), fill=(90, 170, 240), outline=(20, 20, 20), width=5)
        wx = sx + store.width - weight.width // 2 - 20
        for dx in (-60, 0, 50):                                           # roof cracks
            d.line([(wx + dx, sy + 10), (wx + dx - 25, sy + 60), (wx + dx + 5, sy + 95)], fill=(20, 20, 20), width=7)
        label = "GOING OUT OF BUSINESS"
        tw = sign_font.getlength(label) + 60
        by = H - 150
        d.rectangle((cx - tw / 2, by, cx + tw / 2, by + 95), fill=(225, 35, 35), outline=(20, 20, 20), width=8)
        d.text((cx, by + 48), label, font=sign_font, fill="white", anchor="mm")
        im.paste(weight, (wx - weight.width // 2, sy - weight.height + 75), weight)
        im.paste(char, (20, H - char.height + 60), char)
        if prop_im is not None:
            im.paste(prop_im, (330, H - prop_im.height - 10), prop_im)
        d.text((60, 25), l1, font=big, fill="white", stroke_width=11, stroke_fill=(20, 20, 20))
        d.text((60, 230), l2, font=big, fill=c2, stroke_width=11, stroke_fill=(20, 20, 20))
        right = 60 + max(big.getlength(l1), big.getlength(l2))
        arrow(d, (max(760, right + 40), 470), (1390, 250))
        ims[name] = im
        im.resize((1280, 720), Image.LANCZOS).save(out / f"{name}.png")
    ims["thumb_A"].resize((1280, 720), Image.LANCZOS).save(out / "thumbnail.png")
    return ims


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--store", required=True)
    ap.add_argument("--color", default="blue")
    ap.add_argument("--weight", default="DEBT")
    ap.add_argument("--prop", default="")
    ap.add_argument("--a", required=True)
    ap.add_argument("--b", default="THE REAL|KILLER")
    ap.add_argument("--c", required=True)
    a = ap.parse_args()
    red, gold = (230, 35, 35), (255, 205, 40)
    v = {"thumb_A": ("yellow", *a.a.split("|"), red), "thumb_B": ("dark", *a.b.split("|"), gold),
         "thumb_C": ("yellow", *a.c.split("|"), red)}
    make(a.out, a.store, a.color, a.weight, a.prop, v)
    print("saved thumb_A/B/C + thumbnail.png in", a.out)


if __name__ == "__main__":
    main()
