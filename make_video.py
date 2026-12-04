"""Render a "Money x History" motion-typography video from a voiceover and its subtitles.

Usage:
  python make_video.py data/<date>/<folder>              -> video.mp4 (16:9, 1080p) + thumbnail.png
  python make_video.py data/<date>/<folder> --name short1 --vertical   -> short1.mp4 (9:16)
  python make_video.py <folder> --preview 30             -> first 30 seconds only, plus still PNGs

Needs <name>.mp3 and <name>.srt (made by voice.py). Optional video.yaml in the folder:
  title: "..."                 # thumbnail / end card
  thumb: {big: "$400M A YEAR", small: "TOYS R US"}
  chapters: [{at: "text in a sentence", title: "The Amazon Deal", label: "2000"}]
  stats:    [{at: "text in a sentence", big: "$50M", sub: "PER YEAR TO AMAZON"}]
"""
import argparse
import re
import subprocess
import sys
from pathlib import Path

import imageio_ffmpeg
import yaml
from PIL import Image, ImageDraw, ImageFilter, ImageFont

FONTS = Path("C:/Windows/Fonts")
BRAND = ("MONEY", "×", "HISTORY")
GOLD = (232, 182, 62)
WHITE = (244, 241, 232)
GREY = (150, 156, 170)
BG_TOP, BG_BOTTOM = (14, 18, 30), (6, 8, 14)
FPS = 30
NUMBER_WORDS = {"million", "billion", "trillion", "thousand", "hundred", "percent", "dollars", "dollar"}


def font(name, size, variation=None):
    f = ImageFont.truetype(str(FONTS / name), size)
    if variation:
        try:
            f.set_variation_by_name(variation)
        except Exception:
            pass
    return f


def parse_srt(path):
    cues = []
    for block in re.split(r"\n\s*\n", path.read_text(encoding="utf-8").strip()):
        lines = block.strip().splitlines()
        if len(lines) < 3:
            continue
        m = re.match(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)", lines[1])
        if not m:
            continue
        g = [int(x) for x in m.groups()]
        start = g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000
        end = g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000
        cues.append({"start": start, "end": end, "text": " ".join(lines[2:]).strip()})
    return cues


def audio_duration(mp3):
    out = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-i", str(mp3)], capture_output=True, text=True).stderr
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", out)
    return int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])


def mix(c1, c2, a):
    return tuple(int(c1[i] + (c2[i] - c1[i]) * a) for i in range(3))


def ease(x):
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


class Renderer:
    def __init__(self, W, H, spec):
        self.W, self.H, self.spec = W, H, spec
        self.vertical = H > W
        s = W / 1920 if not self.vertical else 1080 / 1920 * 1.55
        self.s = s
        self.f_body = font("segoeuib.ttf", int((76 if self.vertical else 62)))
        self.f_body_small = font("segoeuib.ttf", int((60 if self.vertical else 46)))
        self.f_big = font("bahnschrift.ttf", int(230 if self.vertical else 220), "Bold")
        self.f_sub = font("bahnschrift.ttf", int(50 if self.vertical else 44), "SemiBold")
        self.f_brand = font("bahnschrift.ttf", 34 if self.vertical else 30, "Bold")
        self.f_chapter_small = font("bahnschrift.ttf", 40 if self.vertical else 36, "SemiBold")
        self.f_chapter = font("georgiab.ttf", 104 if self.vertical else 110)
        self.f_mark = font("bahnschrift.ttf", 620 if self.vertical else 560, "Bold")
        self.base = self._base()
        self.bg_cache = {}

    # ---------- static layers ----------
    def _base(self):
        W, H = self.W, self.H
        grad = Image.linear_gradient("L").resize((W, H))
        top, bot = Image.new("RGB", (W, H), BG_TOP), Image.new("RGB", (W, H), BG_BOTTOM)
        img = Image.composite(bot, top, grad)
        # soft gold glow upper-left + vignette
        glow = Image.new("L", (W, H), 0)
        ImageDraw.Draw(glow).ellipse((-W * 0.3, -H * 0.5, W * 0.7, H * 0.6), fill=40)
        glow = glow.filter(ImageFilter.GaussianBlur(W // 8))
        img = Image.composite(Image.new("RGB", (W, H), (60, 46, 20)), img, glow)
        noise = Image.effect_noise((W, H), 18).convert("RGB")
        img = Image.blend(img, noise, 0.035)
        return img

    def chapter_bg(self, chapter):
        key = chapter.get("title", "")
        if key in self.bg_cache:
            return self.bg_cache[key]
        W, H = self.W, self.H
        img = self.base.copy()
        d = ImageDraw.Draw(img)
        label = chapter.get("label", "")
        if label:  # huge faint watermark
            mark = Image.new("L", (W, H), 0)
            md = ImageDraw.Draw(mark)
            bb = md.textbbox((0, 0), label, font=self.f_mark)
            x = W - (bb[2] - bb[0]) - int(W * 0.04) if not self.vertical else (W - (bb[2] - bb[0])) // 2
            y = H - (bb[3] - bb[1]) - int(H * 0.12) if not self.vertical else int(H * 0.62)
            md.text((x - bb[0], y - bb[1]), label, font=self.f_mark, fill=16)
            img = Image.composite(Image.new("RGB", (W, H), GOLD), img, mark)
            d = ImageDraw.Draw(img)
        # brand top-left
        m = int(56 if not self.vertical else 70)
        x = m
        for i, part in enumerate(BRAND):
            col = GOLD if i == 1 else WHITE
            d.text((x, m), part, font=self.f_brand, fill=col)
            x += d.textlength(part + " ", font=self.f_brand)
        # chapter name top-right
        if chapter.get("title"):
            t = chapter["title"].upper()
            tw = d.textlength(t, font=self.f_brand)
            if self.vertical:
                d.text((m, m + 52), t, font=self.f_brand, fill=GREY)
            else:
                d.text((W - m - tw, m), t, font=self.f_brand, fill=GREY)
        self.bg_cache[key] = img
        return img

    # ---------- text layout ----------
    def layout(self, text, fnt, maxw, center_y):
        words = text.split()
        d = ImageDraw.Draw(self.base)
        space = d.textlength(" ", font=fnt)
        lines, cur, curw = [], [], 0
        for w in words:
            ww = d.textlength(w, font=fnt)
            if cur and curw + space + ww > maxw:
                lines.append((cur, curw))
                cur, curw = [], 0
            cur.append((w, ww))
            curw += (space if len(cur) > 1 else 0) + ww
        if cur:
            lines.append((cur, curw))
        asc, desc = fnt.getmetrics()
        lh = int((asc + desc) * 1.18)
        y = center_y - len(lines) * lh // 2
        placed = []
        for line, lw in lines:
            x = (self.W - lw) / 2
            for w, ww in line:
                placed.append((w, x, y))
                x += ww + space
            y += lh
        return placed

    def is_hot(self, word, extra):
        w = re.sub(r"[^\w$%\-']", "", word.lower())
        return bool(re.search(r"[\d$%]", word)) or w in NUMBER_WORDS or w in extra

    def prepare(self, cue):
        kind = cue.get("kind", "text")
        maxw = int(self.W * (0.84 if self.vertical else 0.72))
        if kind == "stat":
            cy = int(self.H * (0.68 if self.vertical else 0.74))
            cue["placed"] = self.layout(cue["text"], self.f_body_small, maxw, cy)
            cue["font"] = self.f_body_small
        elif kind == "chapter":
            cy = int(self.H * (0.72 if self.vertical else 0.78))
            cue["placed"] = self.layout(cue["text"], self.f_body_small, maxw, cy)
            cue["font"] = self.f_body_small
        else:
            fnt = self.f_body
            placed = self.layout(cue["text"], fnt, maxw, int(self.H * 0.5))
            if len({p[2] for p in placed}) > (6 if self.vertical else 4):
                fnt = self.f_body_small
                placed = self.layout(cue["text"], fnt, maxw, int(self.H * 0.5))
            cue["placed"], cue["font"] = placed, fnt
        # reveal timing per word, proportional to characters, over 85% of the spoken time
        spoken = max(0.4, (cue["end"] - cue["start"]) * 0.9)
        total = sum(len(w) + 1 for w, _, _ in cue["placed"]) or 1
        acc, times = 0, []
        for w, _, _ in cue["placed"]:
            times.append(cue["start"] + spoken * acc / total)
            acc += len(w) + 1
        cue["times"] = times

    # ---------- frame ----------
    def frame(self, t, cue, chapter, progress, extra_hot):
        img = self.chapter_bg(chapter).copy()
        d = ImageDraw.Draw(img)
        W, H = self.W, self.H
        local = t - cue["start"]
        kind = cue.get("kind", "text")
        if kind == "stat":
            a = ease(local / 0.35)
            big = cue["big"]
            bb = d.textbbox((0, 0), big, font=self.f_big)
            bw = bb[2] - bb[0]
            y = int(H * (0.36 if self.vertical else 0.30)) + int((1 - a) * 40)
            d.text(((W - bw) / 2 - bb[0], y - bb[1]), big, font=self.f_big, fill=mix(BG_TOP, GOLD, a))
            sub = cue.get("sub", "")
            if sub:
                a2 = ease((local - 0.2) / 0.35)
                sw = d.textlength(sub, font=self.f_sub)
                sy = y + (bb[3] - bb[1]) + int(48 * (1.4 if self.vertical else 1))
                d.text(((W - sw) / 2, sy), sub, font=self.f_sub, fill=mix(BG_TOP, WHITE, a2))
                lw = int(min(sw, W * 0.5) * a2)
                d.rectangle(((W - lw) / 2, sy - 22, (W + lw) / 2, sy - 18), fill=GOLD)
        elif kind == "chapter":
            a = ease(local / 0.4)
            small = cue["chapter_no"]
            sw = d.textlength(small, font=self.f_chapter_small)
            cy = int(H * (0.36 if self.vertical else 0.34))
            d.text(((W - sw) / 2, cy - 110), small, font=self.f_chapter_small, fill=mix(BG_TOP, GOLD, a))
            title = cue["title"]
            tf = self.f_chapter
            while d.textlength(title, font=tf) > W * 0.88:
                tf = font("georgiab.ttf", tf.size - 6)
            tw = d.textlength(title, font=tf)
            d.text(((W - tw) / 2, cy - 20 + int((1 - a) * 30)), title, font=tf, fill=mix(BG_TOP, WHITE, a))
            lw = int(W * 0.18 * ease((local - 0.15) / 0.5))
            d.rectangle(((W - lw) / 2, cy + 130, (W + lw) / 2, cy + 135), fill=GOLD)
        # words
        fnt = cue["font"]
        for (w, x, y), wt in zip(cue["placed"], cue["times"]):
            if t < wt:
                break
            a = ease((t - wt) / 0.18)
            target = GOLD if self.is_hot(w, extra_hot) else WHITE
            d.text((x, y + int((1 - a) * 14)), w, font=fnt, fill=mix(BG_TOP, target, a))
        # progress bar
        d.rectangle((0, H - 8, int(W * progress), H), fill=GOLD)
        return img

    def end_card(self, t0, t, title):
        img = self.chapter_bg({"title": "", "label": ""}).copy()
        d = ImageDraw.Draw(img)
        W, H = self.W, self.H
        a = ease((t - t0) / 0.5)
        big = "SUBSCRIBE"
        bb = d.textbbox((0, 0), big, font=self.f_big)
        d.text(((W - (bb[2] - bb[0])) / 2 - bb[0], H * 0.32), big, font=self.f_big, fill=mix(BG_TOP, GOLD, a))
        line = "for more money stories from history"
        lw = d.textlength(line, font=self.f_sub)
        d.text(((W - lw) / 2, H * 0.32 + 290), line, font=self.f_sub, fill=mix(BG_TOP, WHITE, a))
        d.rectangle((0, H - 8, W, H), fill=GOLD)
        return img


def match_specials(cues, spec):
    stats = list(spec.get("stats", []))
    chapters = list(spec.get("chapters", []))
    current = {"title": spec.get("intro_title", ""), "label": spec.get("intro_label", "")}
    n = 0
    for c in cues:
        low = c["text"].lower()
        hit = next((ch for ch in chapters if ch["at"].lower() in low), None)
        if hit:
            chapters.remove(hit)
            n += 1
            current = hit
            c.update(kind="chapter", title=hit["title"], chapter_no=f"CHAPTER {n}")
        else:
            st = next((s for s in stats if s["at"].lower() in low), None)
            if st:
                stats.remove(st)
                c.update(kind="stat", big=st["big"], sub=st.get("sub", ""))
        c["chapter"] = current
    for leftover in chapters + stats:
        print(f"warning: no sentence matched '{leftover['at']}'", file=sys.stderr)


def thumbnail(folder, spec):
    th = spec.get("thumb")
    if not th:
        return
    r = Renderer(1280, 720, spec)
    img = r.chapter_bg({"title": "", "label": th.get("label", "")}).copy()
    d = ImageDraw.Draw(img)
    big = font("bahnschrift.ttf", 190, "Bold")
    lines = th["big"].replace("\\n", "\n").splitlines()
    y = 170
    for ln in lines:
        w = d.textlength(ln, font=big)
        d.text(((1280 - w) / 2 + 4, y + 6), ln, font=big, fill=(0, 0, 0))
        d.text(((1280 - w) / 2, y), ln, font=big, fill=GOLD)
        y += 200
    small = font("bahnschrift.ttf", 64, "Bold")
    w = d.textlength(th["small"], font=small)
    d.rectangle(((1280 - w) / 2 - 24, y + 10, (1280 + w) / 2 + 24, y + 100), fill=(190, 30, 36))
    d.text(((1280 - w) / 2, y + 18), th["small"], font=small, fill=WHITE)
    out = folder / "thumbnail.png"
    img.save(out)
    print(f"saved {out}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--name", default="voiceover")
    ap.add_argument("--vertical", action="store_true")
    ap.add_argument("--preview", type=float, default=0)
    args = ap.parse_args()

    folder = Path(args.folder)
    spec_path = folder / "video.yaml"
    spec = yaml.safe_load(spec_path.read_text(encoding="utf-8")) if spec_path.exists() else {}
    if args.vertical:
        spec = {**spec, **spec.get("vertical_overrides", {})}
    mp3, srt = folder / f"{args.name}.mp3", folder / f"{args.name}.srt"
    cues = parse_srt(srt)
    dur = audio_duration(mp3)
    end_len = 3.0
    total = dur + end_len
    for i, c in enumerate(cues):  # each sentence stays until the next starts
        c["end"] = cues[i + 1]["start"] if i + 1 < len(cues) else dur
    if args.name == "voiceover":
        match_specials(cues, spec)
    else:
        for c in cues:
            c["chapter"] = {"title": spec.get("short_title", ""), "label": spec.get("intro_label", "")}

    W, H = (1080, 1920) if args.vertical else (1920, 1080)
    r = Renderer(W, H, spec)
    for c in cues:
        r.prepare(c)
    extra = {w.lower() for w in spec.get("highlight", [])}

    limit = args.preview or total
    out = folder / (("preview_" if args.preview else "") + ("video" if args.name == "voiceover" else args.name) + ".mp4")
    ff = imageio_ffmpeg.get_ffmpeg_exe()
    cmd = [ff, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
           "-i", "-", "-i", str(mp3), "-af", f"apad=pad_dur={end_len}", "-c:v", "libx264", "-preset", "medium",
           "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-t", f"{limit:.2f}",
           "-movflags", "+faststart", str(out)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    frames = int(limit * FPS)
    ci, cache = 0, None
    stills = {int(x * FPS) for x in (1, limit * 0.3, limit * 0.6, limit * 0.9)} if args.preview else set()
    for f in range(frames):
        t = f / FPS
        while ci + 1 < len(cues) and t >= cues[ci + 1]["start"]:
            ci, cache = ci + 1, None
        cue = cues[ci]
        if t >= dur:
            img = r.end_card(dur, t, spec.get("title", ""))
        elif t < cue["start"]:
            img = r.chapter_bg(cue["chapter"]).copy()
        else:
            settled = t > cue["times"][-1] + 0.25 and t - cue["start"] > 0.9
            if settled and cache is not None:
                img = cache.copy()
            else:
                img = r.frame(t, cue, cue["chapter"], 0, extra)
                if settled:
                    cache = img.copy()
            ImageDraw.Draw(img).rectangle((0, H - 8, int(W * t / total), H), fill=GOLD)
        if f in stills:
            img.save(folder / f"still_{f // FPS:04d}.png")
        proc.stdin.write(img.tobytes())
        if f % (FPS * 30) == 0:
            print(f"  {t:6.0f}s / {limit:.0f}s", flush=True)
    proc.stdin.close()
    proc.wait()
    print(f"saved {out}")
    if args.name == "voiceover" and not args.preview:
        thumbnail(folder, spec)


if __name__ == "__main__":
    main()
