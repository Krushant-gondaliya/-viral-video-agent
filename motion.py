"""Animated renderer for code-drawn cartoon scenes (used by cartoon.py when a folder has draw.txt).

- Every scene is cut into camera shots of at most ~1.9 s: a wide shot where the elements pop in,
  then close-ups on the characters and props, with a small camera drift.
- Scene backgrounds come from "bg kind=..." in draw.txt.
- All narration appears on screen word by word, in sync with the voice (word timings from timing.json).
- Sound effects (whoosh on cuts, pops, thump / cash on captions) are synthesised and mixed under the voice.
"""
import asyncio
import gc
import json
import math
import re
import subprocess
import tempfile
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import toon

W, H, FPS, SR = 1920, 1080, 30, 44100
SHOT_MAX = 1.9
CAP_FONT = toon.FONT


# ------------------------------------------------------------------ voice with word timings (Edge TTS)
def voice_edge(folder, texts, voice, rate, ff, duration):
    import edge_tts
    tmp = Path(tempfile.mkdtemp())
    sem = asyncio.Semaphore(6)
    words = [None] * len(texts)

    async def one(i, text):
        async with sem:
            for attempt in range(4):
                try:
                    comm = edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary")
                    wl, audio = [], bytearray()
                    async for ch in comm.stream():
                        if ch["type"] == "audio":
                            audio += ch["data"]
                        elif ch["type"] == "WordBoundary":
                            wl.append((ch["offset"] / 1e7, ch["duration"] / 1e7, ch["text"]))
                    (tmp / f"{i:03d}.mp3").write_bytes(bytes(audio))
                    words[i] = wl
                    return
                except Exception:
                    await asyncio.sleep(2 + attempt * 3)
            raise SystemExit(f"edge-tts failed on scene {i + 1}")

    async def run():
        await asyncio.gather(*(one(i, t) for i, t in enumerate(texts)))
    asyncio.run(run())

    starts, all_words, t, wavs = [], [], 0.0, []
    for i, wl in enumerate(words):
        a = max(0.0, wl[0][0] - 0.05) if wl else 0.0
        b = (wl[-1][0] + wl[-1][1] + 0.10) if wl else None
        wav = tmp / f"{i:03d}.wav"
        cmd = [ff, "-y", "-loglevel", "error", "-ss", f"{a:.3f}", "-i", str(tmp / f"{i:03d}.mp3")]
        if b:
            cmd += ["-t", f"{b - a:.3f}"]
        cmd += ["-af", "apad=pad_dur=0.08", "-ar", str(SR), "-ac", "1", str(wav)]
        subprocess.run(cmd, check=True)
        starts.append(t)
        tokens = texts[i].split()
        shown = tokens if len(tokens) == len(wl) else [w[2] for w in wl]
        for (off, dur, _), txt in zip(wl, shown):
            all_words.append([round(t + off - a, 3), round(dur, 3), txt, i])
        t += duration(wav)
        wavs.append(wav)
    lst = tmp / "list.txt"
    lst.write_text("".join(f"file '{w.as_posix()}'\n" for w in wavs), encoding="utf-8")
    out = folder / "voice.mp3"
    subprocess.run([ff, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                    "-c:a", "libmp3lame", "-b:a", "192k", str(out)], check=True)
    total = duration(out)
    (folder / "scene_times.json").write_text(json.dumps({"starts": starts, "duration": total}, indent=1))
    (folder / "timing.json").write_text(json.dumps({"starts": starts, "duration": total, "words": all_words}))
    return total


# ------------------------------------------------------------------ sound effects
def _env(n, attack, decay):
    t = np.arange(n) / SR
    return np.minimum(1, t / max(attack, 1e-4)) * np.exp(-t / decay)


def sfx_whoosh():
    n = int(0.32 * SR)
    noise = np.random.default_rng(1).standard_normal(n)
    spec = np.fft.rfft(noise)
    f = np.fft.rfftfreq(n, 1 / SR)
    spec *= np.exp(-((np.log(f + 1) - np.log(1400)) ** 2) / 0.6)
    x = np.fft.irfft(spec, n)
    env = np.sin(np.linspace(0, np.pi, n)) ** 2
    return 0.08 * x / (np.abs(x).max() + 1e-9) * env


def sfx_pop():
    n = int(0.09 * SR)
    t = np.arange(n) / SR
    freq = 300 + 700 * np.exp(-t * 60)
    return 0.22 * np.sin(2 * np.pi * np.cumsum(freq) / SR) * _env(n, 0.002, 0.03)


def sfx_thump():
    n = int(0.25 * SR)
    t = np.arange(n) / SR
    freq = 70 + 120 * np.exp(-t * 30)
    return 0.45 * np.sin(2 * np.pi * np.cumsum(freq) / SR) * _env(n, 0.002, 0.08)


def sfx_cash():
    n = int(0.6 * SR)
    t = np.arange(n) / SR
    out = np.zeros(n)
    for start, f in ((0.0, 1318.5), (0.08, 1760.0), (0.08, 2637.0)):
        k = int(start * SR)
        tt = t[: n - k]
        out[k:] += np.sin(2 * np.pi * f * tt) * np.exp(-tt / 0.18)
    return 0.12 * out


def write_wav(path, x):
    x = np.clip(x, -1, 1)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((x * 32767).astype("<i2").tobytes())


# ------------------------------------------------------------------ camera plan
def closeup(e):
    """Camera (z, cx, cy) that frames one element between the top caption and the bottom subtitles."""
    x0, y0 = e["pos"]
    bw, bh = e["size"]
    top, bottom = 200, H - 150          # free screen area
    if e["char"]:
        # medium close-up: head to about the waist, character on the third opposite to where it looks
        visible = 0.62 * bh
        z = max(1.3, min(2.3, (bottom - top) / visible))
        cy = y0 + (H / 2 - top) / z
        side = -1 if e.get("look", 0) > 0 else (1 if e.get("look", 0) < 0 else 0)
        cx = x0 + bw / 2 - side * (W * 0.16) / z
    else:
        z = max(1.3, min(2.8, W * 0.5 / max(bw, 1), (bottom - top) * 0.85 / max(bh, 1)))
        mid = (top + bottom) / 2
        cx, cy = x0 + bw / 2, y0 + bh / 2 + (H / 2 - mid) / z
    return z, cx, cy


def plan_shots(starts, total, elements_per_scene):
    shots = []
    for i, s0 in enumerate(starts):
        s1 = starts[i + 1] if i + 1 < len(starts) else total
        dur = s1 - s0
        n = max(1, math.ceil(dur / SHOT_MAX))
        els = elements_per_scene[i]
        chars = [e for e in els if e["char"]]
        skip = {"desk", "hole", "court_scene", "podium", "text", "map", "crowd"}
        props = [e for e in els if not e["char"] and e["size"][0] < W * 0.7 and e.get("kind") not in skip]
        targets = []
        for k in range(max(len(chars), len(props))):  # alternate character / prop close-ups
            if k < len(chars):
                targets.append(chars[k])
            if k < len(props):
                targets.append(props[k])
        for j in range(n):
            a = s0 + dur * j / n
            if j == 0 or not targets:
                z, cx, cy = 1.1, W / 2, H * 0.55
            elif j % 3 == 0:
                z, cx, cy = 1.3, W / 2, H * 0.55   # medium shot every third cut
            else:
                z, cx, cy = closeup(targets[(j - 1) % len(targets)])
            drift = (-1) ** (i + j) * 18.0
            shots.append({"scene": i, "t0": a, "t1": s0 + dur * (j + 1) / n, "z": z, "cx": cx, "cy": cy,
                          "drift": drift, "first": j == 0})
    return shots


def clamp_center(cx, cy, z):
    hw, hh = W / (2 * z), H / (2 * z)
    return min(max(cx, hw), W - hw), min(max(cy, hh), H - hh)


# ------------------------------------------------------------------ text
def font(size):
    return ImageFont.truetype(str(CAP_FONT), int(size))


def text_img(txt, size, fill, stroke=8, stroke_fill=(20, 20, 20)):
    f = font(size)
    bb = f.getbbox(txt, stroke_width=stroke)
    im = Image.new("RGBA", (bb[2] - bb[0] + 8, bb[3] - bb[1] + 8), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((4 - bb[0], 4 - bb[1]), txt, font=f, fill=fill, stroke_width=stroke, stroke_fill=stroke_fill)
    return im


def group_words(words):
    groups, cur = [], []
    for w in words:
        if cur and (len(cur) >= 4 or w[3] != cur[-1][3] or re.search(r"[.,!?;:]$", cur[-1][2])):
            groups.append(cur)
            cur = []
        cur.append(w)
    if cur:
        groups.append(cur)
    out = []
    for gi, g in enumerate(groups):
        end = groups[gi + 1][0][0] if gi + 1 < len(groups) else g[-1][0] + g[-1][1] + 0.4
        out.append({"t0": g[0][0], "t1": min(end, g[-1][0] + g[-1][1] + 0.6), "words": g})
    return out


def ease(x):
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


def back(x):
    x = max(0.0, min(1.0, x))
    c = 1.9
    return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2


# ------------------------------------------------------------------ render
def render(folder, scenes, draw_specs, ff, limit=None):
    timing = json.loads((folder / "timing.json").read_text())
    starts, words = timing["starts"], timing["words"]
    total = timing["duration"] + 0.8
    limit = limit or total

    def build(specs, with_images):
        els, bg = [], "yellow"
        for sp in specs:
            kind, a_ = toon.parse(sp)
            if kind == "bg":
                bg = a_.get("kind", "yellow")
                continue
            try:
                im, pos, is_char = toon.render_element_hi(sp)
            except MemoryError:
                gc.collect()
                im, pos, is_char = toon.render_element_hi(sp)
            if im is None:
                continue
            if not with_images:
                size = (im.width / 2, im.height / 2)
                del im
                gc.collect()
                els.append({"pos": pos, "size": size, "char": kind == "char", "k": len(els), "bob": kind == "char",
                            "spec": sp, "look": float(a_.get("look", 0) or 0), "kind": kind})
                continue
            e = {"pos": pos, "size": (im.width / 2, im.height / 2), "char": is_char, "k": len(els),
                 "bob": kind == "char", "spec": sp, "im": im}
            e["blink"] = toon.render_element_hi(sp, blink=True)[0] if kind == "char" else None
            els.append(e)
        return els, bg

    # first pass: layout only (images are rebuilt per scene while rendering, to save memory)
    print("  laying out scenes...", flush=True)
    meta, per_scene, bgs, bg_cache = {}, [], [], {}
    for specs in draw_specs:
        key = tuple(specs)
        if key not in meta:
            meta[key] = build(specs, False)
        els, bg = meta[key]
        per_scene.append(els)
        bgs.append(bg)
    img_cache = {}

    def scene_images(i):
        key = tuple(draw_specs[i])
        if key not in img_cache:
            img_cache.clear()
            gc.collect()
            img_cache[key] = build(draw_specs[i], True)[0]
        return img_cache[key]

    shots = plan_shots(starts, timing["duration"], per_scene)
    groups = group_words(words)

    # sound effects track
    n_samples = int((total + 1) * SR)
    track = np.zeros(n_samples)
    fx = {"whoosh": sfx_whoosh(), "pop": sfx_pop(), "thump": sfx_thump(), "cash": sfx_cash()}

    def add(name, t):
        k = int(t * SR)
        x = fx[name][: max(0, n_samples - k)]
        track[k:k + len(x)] += x

    for sh in shots:
        if sh["first"] and sh["t0"] > 0.05 and scenes[sh["scene"]].get("cap"):
            add("whoosh", max(0, sh["t0"] - 0.12))
        if sh["first"]:
            for e in per_scene[sh["scene"]][:3]:
                add("pop", sh["t0"] + 0.1 * e["k"] + 0.03)
            cap = scenes[sh["scene"]].get("cap")
            if cap:
                add("cash" if "$" in cap else "thump", sh["t0"] + 0.05)
    sfx_path = folder / "sfx.wav"
    write_wav(sfx_path, track)

    out = folder / ("preview.mp4" if limit < total else "video.mp4")
    cmd = [ff, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
           "-i", "-", "-i", str(folder / "voice.mp3"), "-i", str(sfx_path), "-filter_complex",
           "[1:a]apad=pad_dur=1[v];[v][2:a]amix=inputs=2:duration=first:normalize=0[a]",
           "-map", "0:v", "-map", "[a]", "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-t", f"{limit:.2f}", "-movflags", "+faststart", str(out)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

    si, cur_shot, shot_bg, shot_sprites = 0, None, None, None
    gi, cur_group, group_imgs = 0, None, None
    cap_scene, cap_im = None, None
    for f in range(int(limit * FPS)):
        t = f / FPS
        while si + 1 < len(shots) and t >= shots[si + 1]["t0"]:
            si += 1
        sh = shots[si]
        if cur_shot is not sh:
            cur_shot = sh
            z = sh["z"]
            bgk = bgs[sh["scene"]]
            if bgk not in bg_cache:
                bg_cache.clear()
                bg_cache[bgk] = toon.background(bgk)
            bgimg = bg_cache[bgk]
            shot_bg = bgimg.resize((int(W * z), int(H * z)), Image.BILINEAR)
            shot_sprites = []
            for e in scene_images(sh["scene"]):
                sc = z / 2
                size = (max(1, int(e["im"].width * sc)), max(1, int(e["im"].height * sc)))
                im = e["im"].resize(size, Image.LANCZOS)
                bl = e["blink"].resize(size, Image.LANCZOS) if e["blink"] is not None else None
                shot_sprites.append((e, im, bl))
        z = sh["z"]
        local = t - sh["t0"]
        cx, cy = clamp_center(sh["cx"] + sh["drift"] * local, sh["cy"], z)
        ox, oy = int(cx * z - W / 2), int(cy * z - H / 2)
        frame = shot_bg.crop((ox, oy, ox + W, oy + H))
        for e, im, bl in shot_sprites:
            sx = (e["pos"][0] - cx) * z + W / 2
            sy = (e["pos"][1] - cy) * z + H / 2
            if e["bob"]:
                sy += 5 * z * math.sin(2 * math.pi * (t * 0.9 + e["k"] * 0.3))
                if bl is not None and (t * 0.35 + e["k"] * 0.37) % 1 < 0.045:
                    im = bl
            if sh["first"]:
                appear = sh["t0"] + 0.1 * e["k"]
                if t < appear:
                    continue
                a = (t - appear) / 0.3
                if a < 1:
                    s = max(0.05, back(a))
                    nw, nh = max(1, int(im.width * s)), max(1, int(im.height * s))
                    im2 = im.resize((nw, nh), Image.BILINEAR)
                    frame.paste(im2, (int(sx + (im.width - nw) / 2), int(sy + im.height - nh)), im2)
                    continue
            frame.paste(im, (int(sx), int(sy)), im)

        # caption at the top (scene keyword)
        sc_i = sh["scene"]
        if cap_scene != sc_i:
            cap_scene = sc_i
            cap = scenes[sc_i].get("cap")
            cap_im = text_img(cap, 104, (255, 255, 255), 10) if cap else None
            cap_t0 = starts[sc_i]
        if cap_im is not None:
            a = (t - cap_t0 - 0.05) / 0.35
            if a > 0:
                s = max(0.05, back(a)) * (1 + 0.02 * math.sin(t * 5))
                ang = 6 * (1 - ease(a)) * math.sin(a * 12) if a < 1 else 0
                im = cap_im.resize((max(1, int(cap_im.width * s)), max(1, int(cap_im.height * s))), Image.BILINEAR)
                if ang:
                    im = im.rotate(ang, resample=Image.BILINEAR, expand=True)
                frame.paste(im, ((W - im.width) // 2, 95 - im.height // 2 + 40), im)

        # narration words at the bottom
        while gi + 1 < len(groups) and t >= groups[gi + 1]["t0"]:
            gi += 1
        g = groups[gi] if groups else None
        if g and g["t0"] <= t < g["t1"]:
            if cur_group is not g:
                cur_group = g
                group_imgs = [(w, text_img(w[2], 92, (255, 255, 255), 8), text_img(w[2], 92, (255, 214, 60), 8))
                              for w in g["words"]]
            space = 26
            tw = sum(im.width for _, im, _ in group_imgs) + space * (len(group_imgs) - 1)
            x = (W - tw) / 2
            base = H - 85
            pill_h = max(im.height for _, im, _ in group_imgs) + 24
            pill = Image.new("RGBA", (int(tw + 60), pill_h), (0, 0, 0, 0))
            ImageDraw.Draw(pill).rounded_rectangle((0, 0, pill.width - 1, pill_h - 1), radius=pill_h // 2, fill=(0, 0, 0, 120))
            frame.paste(pill, (int(x - 30), int(base - pill_h / 2)), pill)
            for w, im_w, im_h in group_imgs:
                if t >= w[0]:
                    active = w[0] <= t < w[0] + max(w[1], 0.15)
                    im = im_h if active else im_w
                    a = (t - w[0]) / 0.12
                    s = max(0.05, back(a)) if a < 1 else 1.0
                    if active:
                        s *= 1.08
                    im2 = im if s == 1.0 else im.resize((max(1, int(im.width * s)), max(1, int(im.height * s))), Image.BILINEAR)
                    frame.paste(im2, (int(x + (im.width - im2.width) / 2), int(base - im2.height / 2)), im2)
                x += im_w.width + space

        proc.stdin.write(frame.tobytes())
        if f % (FPS * 30) == 0:
            print(f"  {t:5.0f}s / {limit:.0f}s", flush=True)
    proc.stdin.close()
    proc.wait()
    return out
