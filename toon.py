"""Code-drawn cartoon parts for cartoon.py: simple round-head characters and props, explainer style.

A scene is a list of element strings, e.g.
    "char x=.3 e=sad p=point look=1 shirt=red hat=cap"
    "store x=.7 label=TOYS_{R}_US face=sad"
Underscores in values become spaces; {R} is a backwards R. x/y are fractions of the frame,
s is scale. Every element becomes an antialiased sprite (drawn at 2x, then reduced).
"""
import math
import shlex
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H, SS = 1920, 1080, 2
INK = (28, 28, 30)
OUT = 6
GROUND = 0.93
FONT = Path(__file__).parent / "assets" / "fonts" / "PatrickHandSC-Regular.ttf"
COLORS = {
    "red": (224, 64, 60), "blue": (66, 133, 224), "green": (92, 184, 92), "yellow": (250, 210, 60),
    "orange": (245, 140, 50), "purple": (150, 100, 200), "pink": (245, 150, 180), "gray": (150, 155, 165),
    "black": (45, 45, 50), "white": (250, 250, 250), "brown": (150, 100, 60), "navy": (40, 60, 110),
    "tan": (215, 175, 120), "teal": (60, 170, 170), "gold": (245, 190, 40), "darkgreen": (60, 110, 70),
    "cream": (250, 240, 215), "money": (120, 190, 100), "olive": (110, 120, 60), "sky": (150, 205, 245),
}


@lru_cache(maxsize=64)
def font(size):
    return ImageFont.truetype(str(FONT), max(8, int(size)))


def col(v, default):
    if v is None:
        return default
    return COLORS.get(v, default)


class Pen:
    def __init__(self):
        self.im = Image.new("RGBA", (W * SS, H * SS), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.im)

    @staticmethod
    def p(*v):
        return [int(round(a * SS)) for a in v]

    def ell(self, cx, cy, rx, ry, fill, w=OUT):
        self.d.ellipse(self.p(cx - rx, cy - ry, cx + rx, cy + ry), fill=fill,
                       outline=INK if w else None, width=int(w * SS))

    def rect(self, x0, y0, x1, y1, fill, r=0, w=OUT):
        self.d.rounded_rectangle(self.p(x0, y0, x1, y1), radius=int(r * SS), fill=fill,
                                 outline=INK if w else None, width=int(w * SS))

    def poly(self, pts, fill, w=OUT):
        flat = self.p(*[c for pt in pts for c in pt])
        self.d.polygon(flat, fill=fill)
        if w:
            self.line(list(pts) + [pts[0]], w)

    def line(self, pts, w=OUT, color=INK):
        flat = self.p(*[c for pt in pts for c in pt])
        self.d.line(flat, fill=color, width=int(w * SS), joint="curve")
        for x, y in pts:
            self.d.ellipse(self.p(x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=color)

    def tube(self, pts, width, fill):
        self.line(pts, width, INK)
        self.line(pts, width - 2 * OUT * 0.8, fill)

    def arc(self, cx, cy, rx, ry, a0, a1, w=OUT, color=INK):
        self.d.arc(self.p(cx - rx, cy - ry, cx + rx, cy + ry), a0, a1, fill=color, width=int(w * SS))

    def chord(self, cx, cy, rx, ry, a0, a1, fill, w=OUT):
        self.d.chord(self.p(cx - rx, cy - ry, cx + rx, cy + ry), a0, a1, fill=fill,
                     outline=INK if w else None, width=int(w * SS))

    def text(self, x, y, s, size, color=INK, anchor="mm", stroke=0, stroke_fill=(255, 255, 255)):
        if "{R}" in s:
            return self.text_backwards_r(x, y, s, size, color)
        self.d.text(self.p(x, y), s, font=font(size * SS), fill=color, anchor=anchor,
                    stroke_width=int(stroke * SS), stroke_fill=stroke_fill)

    def text_backwards_r(self, x, y, s, size, color):
        f = font(size * SS)
        parts = s.split("{R}")
        widths = [f.getlength(p) for p in parts]
        rw = f.getlength("R")
        total = sum(widths) + rw * (len(parts) - 1)
        cx = x * SS - total / 2
        for i, part in enumerate(parts):
            self.d.text((cx, y * SS), part, font=f, fill=color, anchor="lm")
            cx += widths[i]
            if i < len(parts) - 1:
                bb = f.getbbox("R", anchor="lm")
                r = Image.new("RGBA", (bb[2] - bb[0] + 4, bb[3] - bb[1] + 4), (0, 0, 0, 0))
                ImageDraw.Draw(r).text((2 - bb[0], 2 - bb[1]), "R", font=f, fill=color, anchor="lm")
                r = r.transpose(Image.FLIP_LEFT_RIGHT)
                self.im.alpha_composite(r, (int(cx), int(y * SS + bb[1] - 2)))
                cx += rw

    def sprite(self):
        bb = self.im.getbbox()
        if not bb:
            return None, (0, 0)
        pad = 4
        bb = (max(0, bb[0] - pad), max(0, bb[1] - pad), min(W * SS, bb[2] + pad), min(H * SS, bb[3] + pad))
        im = self.im.crop(bb)
        im = im.resize((max(1, im.width // SS), max(1, im.height // SS)), Image.LANCZOS)
        return im, (bb[0] / SS, bb[1] / SS)


# ------------------------------------------------------------------ faces & characters
def face(pen, cx, cy, u, e="neutral", look=0.0, blink=False, eye_scale=1.0):
    ex, ey = 30 * u * eye_scale, cy - 6 * u
    big = 1.25 if e in ("shocked", "scared") else 1.0
    for side in (-1, 1):
        x = cx + side * ex
        if blink:
            pen.line([(x - 18 * u, ey), (x + 18 * u, ey)], 5 * u)
        else:
            pen.ell(x, ey, 22 * u * big * eye_scale, 28 * u * big * eye_scale, (255, 255, 255), 5 * u)
            pr = (7 if big > 1 else 10) * u * eye_scale
            dy = 6 * u if e in ("sad", "worried") else 0
            pen.ell(x + look * 8 * u, ey + 3 * u + dy, pr, pr, INK, 0)
            pen.ell(x + look * 8 * u + 3 * u, ey - 1 * u + dy, 3 * u, 3 * u, (255, 255, 255), 0)
        by = ey - 46 * u * eye_scale
        if e in ("sad", "worried", "scared"):
            a, b = (by + 2 * u, by - 12 * u)
        elif e == "angry":
            a, b = (by - 12 * u, by + 6 * u)
        elif e in ("shocked", "happy", "excited"):
            a, b = (by - 10 * u, by - 10 * u)
        elif e == "smug":
            a, b = (by - 6 * u, by) if side < 0 else (by, by - 12 * u)
        else:
            a, b = (by, by)
        outer, inner = x + side * 20 * u, x - side * 14 * u
        pen.line([(outer, a), (inner, b)], 6 * u)
    my = cy + 42 * u
    if e in ("happy", "excited"):
        pen.chord(cx, my - 12 * u, 32 * u, 26 * u, 0, 180, (120, 40, 40), 5 * u)
    elif e == "smile":
        pen.arc(cx, my - 14 * u, 26 * u, 18 * u, 20, 160, 5 * u)
    elif e in ("sad", "worried"):
        pen.arc(cx, my + 14 * u, 24 * u, 16 * u, 200, 340, 5 * u)
    elif e in ("shocked", "scared"):
        pen.ell(cx, my, 14 * u, 18 * u, (120, 40, 40), 5 * u)
    elif e == "angry":
        pen.arc(cx, my + 16 * u, 26 * u, 16 * u, 205, 335, 6 * u)
    elif e == "smug":
        pen.arc(cx + 8 * u, my - 10 * u, 24 * u, 14 * u, 10, 120, 5 * u)
    else:
        pen.line([(cx - 16 * u, my), (cx + 16 * u, my)], 5 * u)


def char(pen, x=0.5, y=GROUND, s=1.0, e="neutral", p="stand", shirt=None, pants=None, hat=None,
         look=0.0, blink=False, mustache=False, glasses=False, hold=None, hair="1", tie=None, dress=None):
    X, Y, u = x * W, y * H, s
    shirt_c = col(shirt, COLORS["white"])
    pants_c = col(pants, (70, 80, 100))
    hip, sh = Y - 105 * u, Y - 235 * u
    hcy, hr = sh - 80 * u, 80 * u
    # legs + shoes
    for side in (-1, 1):
        pen.tube([(X + side * 24 * u, hip), (X + side * 30 * u, Y - 12 * u)], 26 * u, pants_c)
        pen.ell(X + side * 40 * u, Y - 8 * u, 26 * u, 12 * u, (250, 250, 250), 5 * u)
    # torso
    if dress:
        pen.poly([(X - 45 * u, sh - 5 * u), (X + 45 * u, sh - 5 * u), (X + 80 * u, hip + 30 * u),
                  (X - 80 * u, hip + 30 * u)], col(dress, COLORS["pink"]))
    else:
        pen.rect(X - 58 * u, sh - 8 * u, X + 58 * u, hip + 12 * u, shirt_c, 30 * u)
    if shirt in ("black", "navy") or tie:
        pen.poly([(X - 18 * u, sh - 6 * u), (X, sh + 22 * u), (X + 18 * u, sh - 6 * u)], (250, 250, 250), 4 * u)
        pen.poly([(X - 7 * u, sh + 10 * u), (X + 7 * u, sh + 10 * u), (X + 9 * u, sh + 70 * u), (X, sh + 82 * u),
                  (X - 9 * u, sh + 70 * u)], col(tie, COLORS["red"]), 4 * u)
    # arms (hands drawn after the head for poses that touch the face)
    L, R = (X - 52 * u, sh + 18 * u), (X + 52 * u, sh + 18 * u)
    d = 1 if look >= 0 else -1
    poses = {
        "stand": [(L, (X - 72 * u, sh + 75 * u), (X - 78 * u, hip + 10 * u)),
                  (R, (X + 72 * u, sh + 75 * u), (X + 78 * u, hip + 10 * u))],
        "up": [(L, (X - 95 * u, sh - 40 * u), (X - 110 * u, sh - 125 * u)),
               (R, (X + 95 * u, sh - 40 * u), (X + 110 * u, sh - 125 * u))],
        "shrug": [(L, (X - 100 * u, sh + 55 * u), (X - 130 * u, sh - 5 * u)),
                  (R, (X + 100 * u, sh + 55 * u), (X + 130 * u, sh - 5 * u))],
        "hold": [(L, (X - 80 * u, sh + 70 * u), (X - 42 * u, sh + 75 * u)),
                 (R, (X + 80 * u, sh + 70 * u), (X + 42 * u, sh + 75 * u))],
        "hips": [(L, (X - 105 * u, sh + 55 * u), (X - 58 * u, hip - 5 * u)),
                 (R, (X + 105 * u, sh + 55 * u), (X + 58 * u, hip - 5 * u))],
    }
    if p in poses:
        arms = poses[p]
    else:
        front, back = (R, L) if d > 0 else (L, R)
        rest = (back, (back[0] - d * 20 * u, sh + 75 * u), (back[0] - d * 26 * u, hip + 10 * u))
        if p == "point":
            arms = [rest, (front, (front[0] + d * 75 * u, sh + 10 * u), (front[0] + d * 150 * u, sh))]
        elif p == "wave":
            arms = [rest, (front, (front[0] + d * 60 * u, sh - 20 * u), (front[0] + d * 70 * u, sh - 120 * u))]
        elif p == "facepalm":
            arms = [rest, (front, (front[0] + d * 50 * u, sh + 50 * u), (X + d * 10 * u, hcy + 5 * u))]
        elif p == "think":
            arms = [rest, (front, (front[0] + d * 40 * u, sh + 75 * u), (X + d * 30 * u, hcy + 62 * u))]
        elif p == "give":
            arms = [rest, (front, (front[0] + d * 60 * u, sh + 50 * u), (front[0] + d * 135 * u, sh + 40 * u))]
        else:
            arms = poses["stand"]
    late = p in ("facepalm", "think")
    if hold:
        draw_item(pen, hold, X, sh + 60 * u, u * 0.55)
    if not late:
        for a in arms:
            pen.tube(list(a), 22 * u, shirt_c if not dress else (250, 250, 250))
            pen.ell(a[2][0], a[2][1], 15 * u, 15 * u, (255, 255, 255), 5 * u)
    # head
    pen.ell(X, hcy, hr, hr, (255, 255, 255), 6 * u)
    if hair == "1" and hat is None:
        pen.arc(X + 10 * u, hcy - hr - 10 * u, 16 * u, 16 * u, 150, 390, 5 * u)
    if hair == "long":
        pen.chord(X, hcy - 8 * u, hr + 10 * u, hr + 10 * u, 180, 360, col("brown", INK), 5 * u)
    if hair == "pink":
        pen.chord(X, hcy - 8 * u, hr + 12 * u, hr + 12 * u, 180, 360, COLORS["pink"], 5 * u)
    face(pen, X, hcy, u, e, look, blink)
    if mustache:
        pen.rect(X - 22 * u, hcy + 20 * u, X + 22 * u, hcy + 30 * u, INK, 5 * u, 0)
    if glasses:
        for side in (-1, 1):
            pen.rect(X + side * 30 * u - 26 * u, hcy - 22 * u, X + side * 30 * u + 26 * u, hcy + 10 * u, INK, 8 * u, 0)
        pen.line([(X - 6 * u, hcy - 12 * u), (X + 6 * u, hcy - 12 * u)], 5 * u)
    if hat:
        hat_c = {"cap": COLORS["red"], "army": (110, 120, 70), "fedora": (120, 90, 60),
                 "top": COLORS["black"], "santa": COLORS["red"], "grad": COLORS["black"],
                 "hard": COLORS["yellow"]}.get(hat, col(hat, COLORS["red"]))
        if hat == "top":
            pen.rect(X - 55 * u, hcy - hr - 95 * u, X + 55 * u, hcy - hr + 15 * u, hat_c, 6 * u)
            pen.rect(X - 85 * u, hcy - hr + 5 * u, X + 85 * u, hcy - hr + 22 * u, hat_c, 6 * u)
        elif hat == "fedora":
            pen.ell(X, hcy - hr + 12 * u, 110 * u, 18 * u, hat_c)
            pen.rect(X - 62 * u, hcy - hr - 50 * u, X + 62 * u, hcy - hr + 10 * u, hat_c, 22 * u)
        elif hat == "santa":
            pen.poly([(X - 75 * u, hcy - 45 * u), (X + 75 * u, hcy - 45 * u), (X + 110 * u, hcy - 140 * u)], hat_c)
            pen.ell(X + 112 * u, hcy - 140 * u, 16 * u, 16 * u, (255, 255, 255))
            pen.rect(X - 82 * u, hcy - 60 * u, X + 82 * u, hcy - 35 * u, (255, 255, 255), 12 * u)
        else:
            pen.chord(X, hcy - 48 * u, hr * 0.92, hr * 0.9, 180, 360, hat_c, 6 * u)
            bx = X + d * 60 * u
            pen.rect(bx - 55 * u, hcy - 56 * u, bx + 55 * u, hcy - 42 * u, hat_c, 7 * u)
    if late:
        for a in arms:
            pen.tube(list(a), 22 * u, shirt_c)
            pen.ell(a[2][0], a[2][1], 15 * u, 15 * u, (255, 255, 255), 5 * u)


def crowd(pen, x=0.5, y=GROUND, s=0.5, n=5, e="happy", spread=0.6, p="up", shirts="red,blue,green,orange,purple,teal,pink"):
    cs = shirts.split(",")
    n = int(n)
    for i in range(n):
        xi = x - spread / 2 + spread * (i / max(1, n - 1))
        char(pen, xi, y - (i % 2) * 0.02, s * (0.92 + 0.08 * (i % 2)), e, p, cs[i % len(cs)], look=(0.5 - i / max(1, n - 1)))


# ------------------------------------------------------------------ props
def building(pen, X, Y, w, h, wall, label=None, label_bg=None, label_col=(255, 255, 255), face_e=None, u=1):
    pen.rect(X - w / 2, Y - h, X + w / 2, Y, wall, 6 * u)
    if label:
        pen.rect(X - w / 2 - 10 * u, Y - h - 20 * u, X + w / 2 + 10 * u, Y - h + 70 * u, label_bg or COLORS["red"], 8 * u)
        pen.text(X, Y - h + 25 * u, label, 60 * u, label_col)
    if face_e:
        face(pen, X, Y - h * 0.55, u * 1.2, face_e)
    else:
        for side in (-1, 1):
            pen.rect(X + side * w * 0.3 - 55 * u, Y - h * 0.62, X + side * w * 0.3 + 55 * u, Y - h * 0.3, COLORS["sky"], 6 * u, 5 * u)
    pen.rect(X - 50 * u, Y - h * 0.38 if not face_e else Y - 110 * u, X + 50 * u, Y, (120, 160, 210), 6 * u, 5 * u)



def shrimp_draw(pen, X, Y, u, feelers=True):
    """A C-shaped shrimp: curled segments (tail drawn first), tail fan, eye and feelers."""
    import math as _m
    pts = []
    for j in range(9):
        ang = _m.radians(190 + j * 27)
        pts.append((X + 62 * u * _m.cos(ang), Y + 62 * u * _m.sin(ang), (42 - j * 2.6) * u))
    tx, ty, _ = pts[-1]
    a_ = _m.radians(190 + 9 * 27)
    fx, fy = X + 62 * u * _m.cos(a_), Y + 62 * u * _m.sin(a_)
    pen.poly([(tx, ty), (fx - 40 * u, fy + 10 * u), (fx - 5 * u, fy + 40 * u)], (240, 120, 70), 5 * u)
    for cx_, cy_, rr in reversed(pts):
        pen.ell(cx_, cy_, rr, rr, (247, 150, 90), 5 * u)
    hx, hy, _ = pts[0]
    pen.ell(hx - 10 * u, hy - 12 * u, 8 * u, 8 * u, (30, 30, 30), 0)
    if feelers:
        pen.line([(hx - 25 * u, hy - 15 * u), (hx - 95 * u, hy - 80 * u)], 4 * u)
        pen.line([(hx - 28 * u, hy - 5 * u), (hx - 105 * u, hy - 35 * u)], 4 * u)

def draw_item(pen, kind, X, Y, u, **k):
    label = k.get("label")
    if kind == "store":
        building(pen, X, Y, 560 * u, 360 * u, (235, 235, 240), label or "TOYS {R} US", col(k.get("c"), COLORS["blue"]),
                 face_e=k.get("face"), u=u)
        if not k.get("face"):
            for i, c in enumerate(("red", "yellow", "green")):
                pen.ell(X - 170 * u + i * 35 * u, Y - 155 * u, 14 * u, 14 * u, COLORS[c], 4 * u)
    elif kind == "bigstore":
        building(pen, X, Y, 820 * u, 380 * u, (225, 225, 230), label or "BIG STORE", col(k.get("c"), COLORS["blue"]), u=u)
    elif kind == "bank":
        pen.rect(X - 260 * u, Y - 300 * u, X + 260 * u, Y, (240, 230, 205), 6 * u)
        pen.poly([(X - 300 * u, Y - 300 * u), (X + 300 * u, Y - 300 * u), (X, Y - 420 * u)], (240, 230, 205))
        pen.text(X, Y - 345 * u, label or "BANK", 60 * u)
        for i in range(5):
            cx = X - 200 * u + i * 100 * u
            pen.rect(cx - 18 * u, Y - 280 * u, cx + 18 * u, Y - 20 * u, (255, 250, 235), 4 * u, 4 * u)
    elif kind == "house":
        pen.rect(X - 170 * u, Y - 250 * u, X + 170 * u, Y, col(k.get("c"), COLORS["cream"]))
        pen.poly([(X - 210 * u, Y - 245 * u), (X + 210 * u, Y - 245 * u), (X, Y - 400 * u)], COLORS["red"])
        if k.get("face"):
            face(pen, X, Y - 150 * u, u * 1.1, k["face"])
        else:
            pen.rect(X - 130 * u, Y - 200 * u, X - 50 * u, Y - 120 * u, COLORS["sky"], 4 * u)
            pen.rect(X + 50 * u, Y - 200 * u, X + 130 * u, Y - 120 * u, COLORS["sky"], 4 * u)
        pen.rect(X - 35 * u, Y - 110 * u, X + 35 * u, Y, COLORS["brown"], 4 * u)
        if label:
            pen.rect(X + 180 * u, Y - 150 * u, X + 330 * u, Y - 70 * u, (255, 255, 255), 4 * u)
            pen.line([(X + 255 * u, Y - 70 * u), (X + 255 * u, Y)], 8 * u)
            pen.text(X + 255 * u, Y - 110 * u, label, 34 * u)
    elif kind == "court":
        building(pen, X, Y, 560 * u, 380 * u, (240, 235, 225), label or "COURT", COLORS["gray"], u=u)
    elif kind == "moneybag":
        pen.ell(X, Y + 30 * u, 110 * u, 100 * u, COLORS["money"])
        pen.poly([(X - 40 * u, Y - 60 * u), (X + 40 * u, Y - 60 * u), (X + 60 * u, Y - 110 * u), (X - 60 * u, Y - 110 * u)], COLORS["money"])
        pen.line([(X - 45 * u, Y - 62 * u), (X + 45 * u, Y - 62 * u)], 10 * u, COLORS["brown"])
        pen.text(X, Y + 35 * u, label or "$", 100 * u, (30, 80, 30))
    elif kind == "cash":
        n = int(k.get("n", 4))
        for i in range(n):
            ox, oy = X + (i % 2) * 18 * u - 9 * u, Y - i * 26 * u
            pen.rect(ox - 120 * u, oy - 34 * u, ox + 120 * u, oy + 34 * u, COLORS["money"], 6 * u, 5 * u)
            pen.ell(ox, oy, 24 * u, 24 * u, (180, 225, 160), 4 * u)
            pen.text(ox, oy, "$", 36 * u, (30, 80, 30))
    elif kind == "card":
        c = col(k.get("c"), COLORS["blue"])
        pen.rect(X - 150 * u, Y - 95 * u, X + 150 * u, Y + 95 * u, c, 18 * u)
        pen.rect(X - 150 * u, Y - 55 * u, X + 150 * u, Y - 20 * u, INK, 0, 0)
        pen.rect(X - 115 * u, Y + 5 * u, X - 55 * u, Y + 50 * u, COLORS["gold"], 6 * u, 4 * u)
        pen.text(X + 60 * u, Y + 55 * u, label or "", 34 * u, (255, 255, 255))
    elif kind == "cards":
        for i in range(int(k.get("n", 6))):
            c = list(COLORS.values())[i % 8]
            pen.rect(X - 150 * u + (i % 3) * 20 * u, Y - i * 40 * u - 60 * u, X + 150 * u + (i % 3) * 20 * u, Y - i * 40 * u + 40 * u, c, 14 * u)
    elif kind == "wallet":
        for i, c in enumerate(("blue", "red", "gold")):
            pen.rect(X - 120 * u + i * 30 * u, Y - 140 * u + i * 10 * u, X + 60 * u + i * 30 * u, Y - 20 * u, COLORS[c], 12 * u)
        pen.rect(X - 170 * u, Y - 90 * u, X + 170 * u, Y + 100 * u, COLORS["brown"], 20 * u)
        if k.get("glow"):
            pen.rect(X - 30 * u, Y - 160 * u, X + 150 * u, Y - 60 * u, COLORS["red"], 12 * u)
    elif kind == "calendar":
        pen.rect(X - 190 * u, Y - 200 * u, X + 190 * u, Y + 200 * u, (255, 255, 255), 16 * u)
        pen.rect(X - 190 * u, Y - 200 * u, X + 190 * u, Y - 110 * u, COLORS["red"], 16 * u)
        for i in (-1, 1):
            pen.rect(X + i * 100 * u - 10 * u, Y - 230 * u, X + i * 100 * u + 10 * u, Y - 170 * u, COLORS["gray"], 5 * u, 4 * u)
        lines = (label or "").split("|")
        pen.text(X, Y - 155 * u, lines[0], 52 * u, (255, 255, 255))
        if len(lines) > 1:
            pen.text(X, Y + 50 * u, lines[1], 150 * u)
    elif kind == "gavel":
        pen.rect(X - 120 * u, Y + 60 * u, X + 120 * u, Y + 100 * u, COLORS["brown"], 10 * u)
        pen.tube([(X - 10 * u, Y - 10 * u), (X + 160 * u, Y - 120 * u)], 26 * u, COLORS["tan"])
        pen.rect(X - 110 * u, Y - 70 * u, X + 40 * u, Y + 20 * u, COLORS["brown"], 16 * u)
    elif kind == "doc":
        pen.rect(X - 140 * u, Y - 185 * u, X + 140 * u, Y + 185 * u, (255, 255, 255), 6 * u)
        for i in range(7):
            pen.line([(X - 100 * u, Y - 130 * u + i * 40 * u), (X + 100 * u, Y - 130 * u + i * 40 * u)], 6 * u, (190, 190, 190))
        if label:
            pen.rect(X - 125 * u, Y - 40 * u, X + 125 * u, Y + 50 * u, (255, 255, 255), 6 * u, 0)
            pen.rect(X - 125 * u, Y - 40 * u, X + 125 * u, Y + 50 * u, (0, 0, 0, 0), 6 * u, 0)
            pen.text(X, Y + 5 * u, label, 58 * u, COLORS["red"], stroke=0)
    elif kind == "box":
        pen.poly([(X - 150 * u, Y - 150 * u), (X + 150 * u, Y - 150 * u), (X + 110 * u, Y - 210 * u), (X - 110 * u, Y - 210 * u)], (225, 185, 130))
        pen.rect(X - 150 * u, Y - 150 * u, X + 150 * u, Y + 120 * u, COLORS["tan"], 4 * u, 6 * u)
        if k.get("face"):
            face(pen, X, Y - 40 * u, u * 0.9, k["face"])
        else:
            pen.arc(X, Y - 10 * u, 90 * u, 50 * u, 20, 160, 10 * u, COLORS["orange"])
    elif kind == "chart":
        pen.rect(X - 220 * u, Y - 170 * u, X + 220 * u, Y + 170 * u, (255, 255, 255), 8 * u)
        pen.line([(X - 180 * u, Y - 130 * u), (X - 180 * u, Y + 130 * u), (X + 180 * u, Y + 130 * u)], 6 * u)
        up = k.get("dir", "up") == "up"
        pts = [(-160, 90), (-90, 40), (-30, 70), (40, -10), (100, 10), (160, -100)]
        if not up:
            pts = [(x_, -y_) for x_, y_ in pts]
        pts = [(X + a * u, Y + b * u) for a, b in pts]
        pen.line(pts, 12 * u, COLORS["green"] if up else COLORS["red"])
    elif kind == "clock":
        pen.ell(X, Y, 120 * u, 120 * u, (255, 255, 255), 8 * u)
        pen.line([(X, Y), (X, Y - 80 * u)], 9 * u)
        pen.line([(X, Y), (X + 60 * u, Y + 20 * u)], 9 * u)
    elif kind == "check":
        pen.rect(X - 300 * u, Y - 120 * u, X + 300 * u, Y + 120 * u, (225, 245, 215), 8 * u)
        pen.text(X - 240 * u, Y - 60 * u, "PAY", 44 * u, anchor="lm")
        pen.line([(X - 150 * u, Y - 50 * u), (X + 250 * u, Y - 50 * u)], 4 * u, (150, 150, 150))
        pen.text(X, Y + 30 * u, label or "$$$", 80 * u, (30, 100, 40))
    elif kind == "sign":
        pen.line([(X, Y), (X, Y - 200 * u)], 14 * u)
        tw = max(200 * u, font(60 * u).getlength(label or "") + 60 * u)
        pen.rect(X - tw / 2, Y - 330 * u, X + tw / 2, Y - 190 * u, col(k.get("c"), (255, 255, 255)), 10 * u)
        pen.text(X, Y - 260 * u, label or "", 60 * u)
    elif kind == "banner":
        tw = font(70 * u).getlength(label or "") + 120 * u
        pen.rect(X - tw / 2, Y - 60 * u, X + tw / 2, Y + 60 * u, col(k.get("c"), COLORS["red"]), 6 * u)
        pen.text(X, Y, label or "", 70 * u, (255, 255, 255))
    elif kind == "trophy":
        pen.chord(X, Y - 120 * u, 110 * u, 110 * u, 0, 180, COLORS["gold"])
        pen.rect(X - 15 * u, Y - 60 * u, X + 15 * u, Y + 10 * u, COLORS["gold"], 4 * u)
        pen.rect(X - 70 * u, Y + 10 * u, X + 70 * u, Y + 50 * u, COLORS["brown"], 6 * u)
    elif kind == "podium":
        for dx, hgt, num in ((-220, 140, "2"), (0, 220, "1"), (220, 100, "3")):
            pen.rect(X + dx * u - 110 * u, Y - hgt * u, X + dx * u + 110 * u, Y, (240, 240, 245), 0)
            pen.text(X + dx * u, Y - hgt * u + 60 * u, num, 80 * u)
    elif kind == "weight":
        pen.arc(X, Y - 160 * u, 50 * u, 50 * u, 180, 360, 18 * u)
        pen.poly([(X - 120 * u, Y - 160 * u), (X + 120 * u, Y - 160 * u), (X + 180 * u, Y + 100 * u), (X - 180 * u, Y + 100 * u)], (70, 70, 80))
        pen.text(X, Y - 20 * u, label or "DEBT", 80 * u, (255, 255, 255))
    elif kind == "fire":
        for i, (c, sc) in enumerate((("red", 1.0), ("orange", 0.75), ("yellow", 0.45))):
            r = 150 * u * sc
            pen.poly([(X - r, Y), (X - r * 0.8, Y - r * 1.2), (X - r * 0.3, Y - r * 0.8), (X, Y - r * 2.0),
                      (X + r * 0.35, Y - r * 0.9), (X + r * 0.8, Y - r * 1.4), (X + r, Y)], COLORS[c], 5 * u if i == 0 else 0)
    elif kind == "computer":
        pen.rect(X - 200 * u, Y - 300 * u, X + 200 * u, Y, (225, 215, 190), 20 * u)
        pen.rect(X - 160 * u, Y - 260 * u, X + 160 * u, Y - 50 * u, col(k.get("c"), (70, 120, 200)), 10 * u)
        pen.text(X, Y - 155 * u, label or "", 54 * u, (255, 255, 255))
        pen.rect(X - 230 * u, Y + 20 * u, X + 230 * u, Y + 70 * u, (225, 215, 190), 10 * u)
    elif kind == "bulb":
        for a in range(0, 360, 45):
            r0, r1 = 150 * u, 200 * u
            pen.line([(X + r0 * math.cos(math.radians(a)), Y - 30 * u + r0 * math.sin(math.radians(a))),
                      (X + r1 * math.cos(math.radians(a)), Y - 30 * u + r1 * math.sin(math.radians(a)))], 8 * u, COLORS["orange"])
        pen.ell(X, Y - 30 * u, 110 * u, 110 * u, (255, 245, 150), 7 * u)
        pen.rect(X - 50 * u, Y + 70 * u, X + 50 * u, Y + 140 * u, COLORS["gray"], 6 * u)
    elif kind == "crib":
        pen.rect(X - 200 * u, Y - 200 * u, X + 200 * u, Y - 150 * u, COLORS["tan"], 6 * u)
        pen.rect(X - 200 * u, Y - 40 * u, X + 200 * u, Y, COLORS["tan"], 6 * u)
        for i in range(9):
            x_ = X - 170 * u + i * 42 * u
            pen.line([(x_, Y - 150 * u), (x_, Y - 40 * u)], 8 * u)
        pen.text(X, Y - 280 * u, label or "", 60 * u)
    elif kind == "toys":
        pen.rect(X - 160 * u, Y - 90 * u, X - 60 * u, Y, COLORS["red"], 6 * u)
        pen.text(X - 110 * u, Y - 45 * u, "A", 60 * u, (255, 255, 255))
        pen.rect(X - 60 * u, Y - 90 * u, X + 40 * u, Y, COLORS["blue"], 6 * u)
        pen.text(X - 10 * u, Y - 45 * u, "B", 60 * u, (255, 255, 255))
        pen.rect(X - 110 * u, Y - 180 * u, X - 10 * u, Y - 90 * u, COLORS["green"], 6 * u)
        pen.text(X - 60 * u, Y - 135 * u, "C", 60 * u, (255, 255, 255))
        pen.ell(X + 140 * u, Y - 120 * u, 60 * u, 60 * u, COLORS["brown"])  # teddy head
        for s_ in (-1, 1):
            pen.ell(X + 140 * u + s_ * 50 * u, Y - 170 * u, 22 * u, 22 * u, COLORS["brown"])
        pen.ell(X + 140 * u, Y - 20 * u, 70 * u, 60 * u, COLORS["brown"])
        pen.ell(X + 140 * u, Y - 120 * u, 60 * u, 60 * u, COLORS["brown"])
        face(pen, X + 140 * u, Y - 125 * u, u * 0.45, "smile")
        pen.ell(X + 260 * u, Y - 50 * u, 50 * u, 50 * u, COLORS["yellow"])
        pen.arc(X + 260 * u, Y - 50 * u, 50 * u, 20 * u, 0, 180, 6 * u, COLORS["red"])
    elif kind == "cart":
        pen.line([(X - 230 * u, Y - 260 * u), (X - 180 * u, Y - 260 * u), (X - 140 * u, Y - 60 * u), (X + 170 * u, Y - 60 * u)], 10 * u)
        pen.poly([(X - 175 * u, Y - 230 * u), (X + 210 * u, Y - 230 * u), (X + 170 * u, Y - 90 * u), (X - 140 * u, Y - 90 * u)], (210, 215, 225))
        for x_ in (-110, 130):
            pen.ell(X + x_ * u, Y - 25 * u, 25 * u, 25 * u, INK, 0)
        if k.get("full"):
            draw_item(pen, "toys", X, Y - 230 * u, u * 0.7)
    elif kind == "hourglass":
        pen.rect(X - 120 * u, Y - 220 * u, X + 120 * u, Y - 190 * u, COLORS["brown"], 6 * u)
        pen.rect(X - 120 * u, Y + 190 * u, X + 120 * u, Y + 220 * u, COLORS["brown"], 6 * u)
        pen.poly([(X - 95 * u, Y - 190 * u), (X + 95 * u, Y - 190 * u), (X, Y)], (230, 240, 255))
        pen.poly([(X - 95 * u, Y + 190 * u), (X + 95 * u, Y + 190 * u), (X, Y)], (230, 240, 255))
        pen.poly([(X - 75 * u, Y + 190 * u), (X + 75 * u, Y + 190 * u), (X, Y + 60 * u)], COLORS["tan"], 0)
    elif kind == "piggy":
        pen.ell(X, Y, 170 * u, 120 * u, COLORS["pink"])
        for x_ in (-90, 70):
            pen.rect(X + x_ * u - 15 * u, Y + 90 * u, X + x_ * u + 25 * u, Y + 150 * u, COLORS["pink"], 8 * u)
        pen.ell(X + 160 * u, Y - 10 * u, 40 * u, 32 * u, (250, 175, 200))
        pen.rect(X - 50 * u, Y - 110 * u, X + 30 * u, Y - 96 * u, INK, 4 * u, 0)
        pen.ell(X + 80 * u, Y - 40 * u, 10 * u, 12 * u, INK, 0)
    elif kind == "board":
        pen.rect(X - 330 * u, Y - 210 * u, X + 330 * u, Y + 210 * u, (60, 100, 70), 6 * u)
        pen.rect(X - 345 * u, Y - 225 * u, X + 345 * u, Y + 225 * u, (0, 0, 0, 0), 4 * u)
        lines = (label or "").split("|")
        for i, ln in enumerate(lines):
            pen.text(X, Y + (i - (len(lines) - 1) / 2) * 90 * u, ln, 80 * u, (250, 250, 250))
    elif kind == "truck":
        pen.rect(X - 300 * u, Y - 300 * u, X + 120 * u, Y - 60 * u, COLORS["orange"], 8 * u)
        pen.text(X - 90 * u, Y - 180 * u, label or "", 70 * u, (255, 255, 255))
        pen.rect(X + 120 * u, Y - 220 * u, X + 280 * u, Y - 60 * u, (240, 240, 245), 20 * u)
        pen.rect(X + 160 * u, Y - 200 * u, X + 260 * u, Y - 140 * u, COLORS["sky"], 6 * u, 5 * u)
        for x_ in (-200, 190):
            pen.ell(X + x_ * u, Y - 50 * u, 50 * u, 50 * u, INK, 0)
            pen.ell(X + x_ * u, Y - 50 * u, 20 * u, 20 * u, COLORS["gray"], 0)
    elif kind == "cloud":
        if k.get("storm"):
            pen.poly([(X - 20 * u, Y + 40 * u), (X + 50 * u, Y + 40 * u), (X + 10 * u, Y + 130 * u), (X + 60 * u, Y + 130 * u),
                      (X - 40 * u, Y + 280 * u), (X - 10 * u, Y + 160 * u), (X - 60 * u, Y + 160 * u)], COLORS["yellow"])
        c = (120, 125, 140) if k.get("storm") else (255, 255, 255)
        for dx, dy, r in ((-130, 10, 90), (0, -40, 120), (130, 10, 90), (60, 40, 80), (-60, 40, 80)):
            pen.ell(X + dx * u, Y + dy * u, r * u, r * u, c, 6 * u)
        for dx, dy, r in ((-130, 10, 84), (0, -40, 114), (130, 10, 84), (60, 40, 74), (-60, 40, 74)):
            pen.ell(X + dx * u, Y + dy * u, r * u, r * u, c, 0)
    elif kind == "arrow":
        x2 = float(k.get("x2", 0.7)) * W
        n = int(abs(x2 - X) / (40 * u))
        for i in range(n):
            a = X + (x2 - X) * i / n
            pen.line([(a, Y), (a + (x2 - X) / n * 0.55, Y)], 8 * u)
        dd = 1 if x2 > X else -1
        pen.poly([(x2, Y), (x2 - dd * 40 * u, Y - 25 * u), (x2 - dd * 40 * u, Y + 25 * u)], INK, 0)
    elif kind == "bubble":
        txt = label or ""
        tw = max(160 * u, font(64 * u).getlength(txt) + 80 * u)
        if k.get("think"):
            pen.ell(X - tw * 0.35, Y + 120 * u, 18 * u, 18 * u, (255, 255, 255))
            pen.ell(X - tw * 0.42, Y + 165 * u, 11 * u, 11 * u, (255, 255, 255))
        else:
            pen.poly([(X - 40 * u, Y + 60 * u), (X - 90 * u, Y + 140 * u), (X, Y + 60 * u)], (255, 255, 255))
        pen.ell(X, Y, tw / 2 + 30 * u, 95 * u, (255, 255, 255))
        pen.text(X, Y, txt, 64 * u)
    elif kind == "monster":
        pen.ell(X, Y, 230 * u, 210 * u, COLORS["purple"])
        pen.chord(X, Y + 40 * u, 150 * u, 110 * u, 0, 180, (90, 20, 30))
        for i in range(5):
            x_ = X - 110 * u + i * 55 * u
            pen.poly([(x_ - 18 * u, Y + 40 * u), (x_ + 18 * u, Y + 40 * u), (x_, Y + 80 * u)], (255, 255, 255), 3 * u)
        for s_ in (-1, 1):
            pen.ell(X + s_ * 70 * u, Y - 100 * u, 40 * u, 45 * u, (255, 255, 255), 5 * u)
            pen.ell(X + s_ * 60 * u, Y - 95 * u, 15 * u, 15 * u, INK, 0)
        pen.text(X, Y - 175 * u, label or "", 54 * u, (255, 255, 255))
    elif kind == "checklist":
        items = (label or "").split("|")
        pen.rect(X - 230 * u, Y - 60 * u - 50 * u * len(items), X + 230 * u, Y + 60 * u + 50 * u * len(items), (255, 255, 255), 8 * u)
        for i, it in enumerate(items):
            yy = Y + (i - (len(items) - 1) / 2) * 100 * u
            pen.text(X - 180 * u, yy, it, 64 * u, anchor="lm")
            pen.line([(X - 200 * u, yy), (X + 200 * u, yy)], 10 * u, COLORS["red"])
    elif kind == "map":
        pts = [(-330, -120), (-150, -150), (100, -140), (260, -170), (330, -80), (290, 30), (200, 80), (160, 170),
               (90, 120), (-60, 130), (-200, 110), (-320, 40)]
        pen.poly([(X + a * u, Y + b * u) for a, b in pts], (150, 205, 130))
        import random
        rnd = random.Random(3)
        for _ in range(int(k.get("n", 12))):
            px, py = X + rnd.uniform(-270, 260) * u, Y + rnd.uniform(-110, 90) * u
            pen.ell(px, py - 22 * u, 16 * u, 16 * u, COLORS["red"], 4 * u)
            pen.line([(px, py - 8 * u), (px, py + 6 * u)], 5 * u)
    elif kind == "plate":
        pen.ell(X, Y, 260 * u, 70 * u, (255, 255, 255))
        for i in range(int(k.get("n", 14))):
            a = (i % 5) * 80 - 160
            b = -(i // 5) * 40 - 20
            shrimp_draw(pen, X + a * u, Y + b * u, u * 0.38, feelers=False)
    elif kind == "lobster":
        red = col(k.get("c"), COLORS["red"])
        for side in (-1, 1):                                   # legs
            for i in range(3):
                pen.line([(X + side * 60 * u, Y + (i * 30 - 10) * u), (X + side * 130 * u, Y + (i * 40 + 20) * u)], 10 * u)
        for i in range(4):                                     # tail segments
            pen.ell(X, Y + (90 + i * 45) * u, (85 - i * 12) * u, 32 * u, red)
        pen.poly([(X, Y + 250 * u), (X - 70 * u, Y + 300 * u), (X + 70 * u, Y + 300 * u)], red)
        for side in (-1, 1):                                   # arms + claws
            pen.tube([(X + side * 50 * u, Y - 40 * u), (X + side * 120 * u, Y - 110 * u), (X + side * 150 * u, Y - 180 * u)], 24 * u, red)
            cx_, cy_ = X + side * 160 * u, Y - 240 * u
            pen.ell(cx_, cy_, 60 * u, 75 * u, red)
            pen.poly([(cx_ - 15 * u, cy_ - 70 * u), (cx_ + 15 * u, cy_ - 70 * u), (cx_, cy_ - 10 * u)], (255, 255, 255), 0)
        pen.ell(X, Y, 85 * u, 110 * u, red)                    # body
        for side in (-1, 1):                                   # antennae
            pen.line([(X + side * 25 * u, Y - 100 * u), (X + side * 90 * u, Y - 260 * u)], 6 * u)
        face(pen, X, Y - 30 * u, u * 0.9, k.get("face", "smile"))
    elif kind == "shrimp":
        n = int(k.get("n", 1))
        for i in range(n):
            sx_ = X + (i - (n - 1) / 2) * 190 * u
            shrimp_draw(pen, sx_, Y, u)
    elif kind == "crab":
        c_ = COLORS["orange"]
        for side in (-1, 1):
            for i in range(3):
                pen.line([(X + side * 80 * u, Y + (i * 20) * u), (X + side * 160 * u, Y + (i * 35 + 40) * u)], 10 * u)
            pen.tube([(X + side * 90 * u, Y - 30 * u), (X + side * 150 * u, Y - 110 * u)], 20 * u, c_)
            pen.ell(X + side * 160 * u, Y - 150 * u, 45 * u, 50 * u, c_)
        pen.ell(X, Y, 130 * u, 80 * u, c_)
        face(pen, X, Y - 10 * u, u * 0.8, k.get("face", "smile"))
    elif kind == "biscuit":
        n = int(k.get("n", 3))
        for i in range(n):
            bx = X + (i - (n - 1) / 2) * 140 * u
            pen.ell(bx, Y, 75 * u, 55 * u, (235, 180, 90))
            for j in range(4):
                pen.ell(bx + (j * 30 - 45) * u, Y - (j % 2) * 15 * u, 8 * u, 6 * u, (250, 220, 90), 0)
            pen.ell(bx - 20 * u, Y + 15 * u, 7 * u, 5 * u, COLORS["darkgreen"], 0)
    elif kind == "tank":
        pen.rect(X - 230 * u, Y - 300 * u, X + 230 * u, Y, (170, 215, 240), 8 * u, 8 * u)
        pen.rect(X - 230 * u, Y - 40 * u, X + 230 * u, Y, (200, 190, 160), 0, 0)
        for i in range(5):
            pen.ell(X + (i * 70 - 150) * u, Y - (100 + (i % 3) * 50) * u, 10 * u, 10 * u, (230, 245, 255), 3 * u)
        if label:
            pen.rect(X - 120 * u, Y - 270 * u, X + 120 * u, Y - 200 * u, (255, 255, 255), 6 * u, 6 * u)
            pen.text(X, Y - 235 * u, label, 50 * u, COLORS["red"])
    elif kind == "tree":
        for i, w_ in enumerate((260, 200, 140)):
            yy = Y - i * 110 * u
            pen.poly([(X - w_ * u, yy - 40 * u), (X + w_ * u, yy - 40 * u), (X, yy - 220 * u)], COLORS["darkgreen"])
        pen.rect(X - 30 * u, Y - 40 * u, X + 30 * u, Y + 20 * u, COLORS["brown"], 4 * u)
        for dx, dy, c in ((-80, -100, "red"), (60, -160, "gold"), (-30, -230, "blue"), (100, -80, "red")):
            pen.ell(X + dx * u, Y + dy * u, 16 * u, 16 * u, COLORS[c], 4 * u)
        pen.poly([(X, Y - 395 * u), (X + 25 * u, Y - 350 * u), (X - 25 * u, Y - 350 * u)], COLORS["gold"])
    elif kind == "gift":
        pen.rect(X - 100 * u, Y - 160 * u, X + 100 * u, Y, col(k.get("c"), COLORS["red"]), 6 * u)
        pen.rect(X - 15 * u, Y - 160 * u, X + 15 * u, Y, COLORS["gold"], 0, 4 * u)
        pen.ell(X - 30 * u, Y - 180 * u, 30 * u, 20 * u, COLORS["gold"])
        pen.ell(X + 30 * u, Y - 180 * u, 30 * u, 20 * u, COLORS["gold"])
    elif kind == "envelope":
        pen.rect(X - 180 * u, Y - 110 * u, X + 180 * u, Y + 110 * u, (250, 245, 230), 6 * u)
        pen.line([(X - 180 * u, Y - 110 * u), (X, Y + 10 * u), (X + 180 * u, Y - 110 * u)], 6 * u)
        pen.text(X, Y + 70 * u, label or "", 54 * u, COLORS["red"])
    elif kind == "key":
        pen.ell(X - 160 * u, Y, 70 * u, 70 * u, COLORS["gold"])
        pen.ell(X - 160 * u, Y, 25 * u, 25 * u, (251, 201, 61))
        pen.rect(X - 95 * u, Y - 18 * u, X + 190 * u, Y + 18 * u, COLORS["gold"], 8 * u)
        pen.rect(X + 120 * u, Y + 18 * u, X + 150 * u, Y + 60 * u, COLORS["gold"], 4 * u)
        pen.rect(X + 160 * u, Y + 18 * u, X + 190 * u, Y + 50 * u, COLORS["gold"], 4 * u)
        pen.text(X + 40 * u, Y - 60 * u, label or "", 54 * u)
    elif kind == "chips":
        for j in range(3):
            for i in range(5):
                c = ("red", "blue", "green")[j]
                pen.ell(X + (j - 1) * 110 * u, Y - i * 22 * u, 50 * u, 16 * u, COLORS[c], 5 * u)
    elif kind == "trash":
        pen.poly([(X - 100 * u, Y - 220 * u), (X + 100 * u, Y - 220 * u), (X + 80 * u, Y), (X - 80 * u, Y)], COLORS["gray"])
        pen.rect(X - 115 * u, Y - 245 * u, X + 115 * u, Y - 215 * u, COLORS["gray"], 8 * u)
        pen.ell(X + 10 * u, Y - 270 * u, 50 * u, 40 * u, (255, 255, 255))
        pen.text(X + 10 * u, Y - 270 * u, label or "", 34 * u)
    elif kind == "hole":
        pen.ell(X, Y, 260 * u, 60 * u, (60, 45, 30))
    elif kind == "desk":
        pen.rect(X - 300 * u, Y - 160 * u, X + 300 * u, Y, COLORS["brown"], 8 * u)
        pen.rect(X - 320 * u, Y - 180 * u, X + 320 * u, Y - 150 * u, (170, 120, 75), 6 * u)
    elif kind == "text":
        pen.text(X, Y, label or "", float(k.get("size", 80)) * u, col(k.get("c"), INK))
    elif kind == "stack":  # stacked dollar bills tower
        for i in range(int(k.get("n", 8))):
            pen.rect(X - 110 * u, Y - (i + 1) * 30 * u, X + 110 * u, Y - i * 30 * u, COLORS["money"], 4 * u, 4 * u)
    elif kind == "court_scene":
        pen.rect(X - 260 * u, Y - 200 * u, X + 260 * u, Y, COLORS["brown"], 8 * u)
        pen.rect(X - 280 * u, Y - 220 * u, X + 280 * u, Y - 190 * u, (170, 120, 75), 6 * u)
        pen.text(X, Y - 100 * u, label or "COURT", 60 * u, (255, 255, 255))
    else:
        raise ValueError(f"unknown element '{kind}'")


# ------------------------------------------------------------------ parsing & sprites
def parse(spec):
    parts = shlex.split(spec)
    kind, args = parts[0], {}
    for p in parts[1:]:
        k, _, v = p.partition("=")
        args[k] = v.replace("_", " ") if k in ("label", "shirts") else v
    return kind, args


def num(args, key, default):
    return float(args.pop(key)) if key in args else default


def render_element(spec, blink=False):
    """Returns (sprite RGBA, (x, y) top-left, is_character)."""
    kind, a = parse(spec)
    pen = Pen()
    x, s = num(a, "x", 0.5), num(a, "s", 1.0)
    if kind == "char":
        y = num(a, "y", GROUND)
        char(pen, x, y, s, a.get("e", "neutral"), a.get("p", "stand"), a.get("shirt"), a.get("pants"), a.get("hat"),
             float(a.get("look", 0)), blink, a.get("mustache") == "1", a.get("glasses") == "1",
             a.get("hold"), a.get("hair", "1"), a.get("tie"), a.get("dress"))
        im, pos = pen.sprite()
        return im, pos, True
    if kind == "crowd":
        y = num(a, "y", GROUND)
        crowd(pen, x, y, s, int(a.get("n", 5)), a.get("e", "happy"), float(a.get("spread", 0.6)), a.get("p", "up"),
              a.get("shirts", "red,blue,green,orange,purple,teal,pink").replace(" ", ","))
        im, pos = pen.sprite()
        return im, pos, False
    ground_kinds = {"store", "bigstore", "bank", "house", "court", "truck", "trash", "cart", "tree", "gift", "desk",
                    "podium", "sign", "crib", "toys", "stack", "court_scene"}
    y = num(a, "y", GROUND if kind in ground_kinds else 0.52)
    draw_item(pen, kind, x * W, y * H, s, **a)
    im, pos = pen.sprite()
    return im, pos, False


# ------------------------------------------------------------------ hi-res sprites & backgrounds
def render_element_hi(spec, blink=False):
    """Like render_element but keeps the 2x sprite (for close-ups). Returns (im2x, (x, y) at 1x, is_char)."""
    kind, a = parse(spec)
    pen = Pen()
    orig = pen.sprite
    pen.sprite = lambda: _sprite_hi(pen)
    try:
        if kind == "char":
            x, s, y = num(a, "x", 0.5), num(a, "s", 1.0), num(a, "y", GROUND)
            char(pen, x, y, s, a.get("e", "neutral"), a.get("p", "stand"), a.get("shirt"), a.get("pants"), a.get("hat"),
                 float(a.get("look", 0)), blink, a.get("mustache") == "1", a.get("glasses") == "1",
                 a.get("hold"), a.get("hair", "1"), a.get("tie"), a.get("dress"))
            return (*_sprite_hi(pen), True)
        if kind == "crowd":
            x, s, y = num(a, "x", 0.5), num(a, "s", 1.0), num(a, "y", GROUND)
            crowd(pen, x, y, s, int(a.get("n", 5)), a.get("e", "happy"), float(a.get("spread", 0.6)), a.get("p", "up"),
                  a.get("shirts", "red,blue,green,orange,purple,teal,pink").replace(" ", ","))
            return (*_sprite_hi(pen), True)
        ground_kinds = {"store", "bigstore", "bank", "house", "court", "truck", "trash", "cart", "tree", "gift", "desk",
                        "podium", "sign", "crib", "toys", "stack", "court_scene"}
        x, s = num(a, "x", 0.5), num(a, "s", 1.0)
        y = num(a, "y", GROUND if kind in ground_kinds else 0.52)
        draw_item(pen, kind, x * W, y * H, s, **a)
        return (*_sprite_hi(pen), False)
    finally:
        pen.sprite = orig


def _sprite_hi(pen):
    bb = pen.im.getbbox()
    if not bb:
        return None, (0, 0)
    pad = 8
    bb = (max(0, bb[0] - pad), max(0, bb[1] - pad), min(W * SS, bb[2] + pad), min(H * SS, bb[3] + pad))
    return pen.im.crop(bb), (bb[0] / SS, bb[1] / SS)


def background(kind):
    """Full-frame background at 2x resolution (RGB)."""
    pen = Pen()
    d = pen.d
    floor = H * 0.80

    def fill(c, y0=0, y1=H):
        d.rectangle(pen.p(0, y0, W, y1), fill=c)

    if kind in ("sky", "street"):
        fill((150, 210, 245))
        for cx, cy, r in ((300, 160, 60), (1500, 120, 70), (1000, 220, 50)):
            for dx in (-1, 0, 1):
                pen.ell(cx + dx * r * 0.9, cy - (dx == 0) * r * 0.4, r, r * 0.8, (255, 255, 255), 0)
        if kind == "street":
            for i, (bx, bw, bh, c) in enumerate(((0, 260, 420, (205, 215, 230)), (300, 220, 520, (190, 200, 220)),
                                                 (1380, 240, 470, (205, 215, 230)), (1660, 260, 560, (190, 200, 220)))):
                pen.rect(bx, floor - bh, bx + bw, floor, c, 0, 0)
                for wy in range(int(floor - bh + 40), int(floor - 40), 90):
                    for wx in range(bx + 30, bx + bw - 40, 70):
                        pen.rect(wx, wy, wx + 36, wy + 50, (235, 240, 250), 0, 0)
            fill((185, 185, 190), floor, floor + 40)
            fill((95, 95, 105), floor + 40, H)
            for x in range(40, W, 260):
                pen.rect(x, floor + 140, x + 130, floor + 154, (245, 220, 90), 4, 0)
        else:
            fill((130, 200, 100), floor, H)
    elif kind == "night":
        fill((30, 40, 75))
        import random
        rnd = random.Random(5)
        for _ in range(60):
            x, y = rnd.uniform(0, W), rnd.uniform(0, floor - 200)
            pen.ell(x, y, 3, 3, (250, 250, 220), 0)
        pen.ell(1650, 160, 70, 70, (250, 245, 210), 0)
        pen.ell(1680, 140, 60, 60, (30, 40, 75), 0)
        for bx, bw, bh in ((0, 300, 380), (320, 240, 300), (1400, 260, 420), (1680, 240, 330)):
            pen.rect(bx, floor - bh, bx + bw, floor, (45, 55, 95), 0, 0)
            for wy in range(int(floor - bh + 40), int(floor - 40), 90):
                for wx in range(bx + 30, bx + bw - 40, 70):
                    if (wx + wy) % 3:
                        pen.rect(wx, wy, wx + 34, wy + 46, (250, 220, 120), 0, 0)
        fill((40, 45, 60), floor, H)
    elif kind in ("room", "office", "court", "bank", "store"):
        wall = {"room": (245, 225, 180), "office": (215, 225, 235), "court": (170, 120, 80),
                "bank": (235, 230, 220), "store": (235, 240, 250)}[kind]
        fl = {"room": (180, 130, 85), "office": (150, 155, 165), "court": (120, 80, 50),
              "bank": (200, 195, 185), "store": (215, 215, 220)}[kind]
        fill(wall)
        fill(fl, floor, H)
        d.line(pen.p(0, floor, W, floor), fill=INK, width=OUT * SS)
        if kind == "room":
            pen.rect(250, 180, 520, 390, (150, 205, 240), 0, 8)
            pen.ell(1650, 220, 70, 70, (255, 255, 255), 7)
            pen.line([(1650, 220), (1650, 175)], 7)
            pen.line([(1650, 220), (1685, 235)], 7)
        elif kind == "office":
            pen.rect(140, 140, 700, 560, (160, 210, 245), 0, 8)
            for bx, bh in ((180, 260), (300, 330), (430, 220), (560, 300)):
                pen.rect(bx, 560 - bh, bx + 90, 556, (120, 150, 190), 0, 0)
            pen.line([(420, 140), (420, 560)], 8)
            pen.rect(1500, 300, 1640, 560, (90, 160, 90), 20, 6)
        elif kind == "court":
            for x in range(0, W, 240):
                pen.rect(x + 20, 80, x + 220, floor - 40, (190, 140, 95), 6, 5)
        elif kind == "bank":
            for x in range(100, W, 330):
                pen.rect(x, 60, x + 80, floor, (250, 248, 240), 0, 6)
        elif kind == "store":
            for sx in (60, 1360):
                for sy in range(150, int(floor - 60), 130):
                    pen.rect(sx, sy + 100, sx + 500, sy + 118, (180, 140, 100), 0, 5)
                    import random
                    rnd = random.Random(sx + sy)
                    for bx in range(sx + 20, sx + 480, 60):
                        c = list(COLORS.values())[rnd.randrange(12)]
                        pen.rect(bx, sy + 40, bx + 45, sy + 100, c, 4, 4)
    elif kind == "red":
        fill((220, 70, 60))
        for i in range(0, W + H, 160):
            d.line(pen.p(i, 0, i - H, H), fill=(200, 55, 50), width=60 * SS)
    elif kind == "chalk":
        fill((55, 95, 70))
    else:  # yellow
        fill((251, 201, 61))
        for i in range(0, W + H, 200):
            d.line(pen.p(i, 0, i - H, H), fill=(248, 193, 50), width=70 * SS)
    return pen.im.convert("RGB")
