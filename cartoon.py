"""Cartoon explainer videos (EverythingProfessor-style) for the Money x History channel.

A video lives in a folder with scenes.yaml (say / cap / img per scene). Steps:

  python cartoon.py prompts <folder>   -> prompts.md: one ready-to-paste image prompt per scene
                                          (save images as <folder>/images/001.png, 002.png, ...)
  python cartoon.py voice   <folder>   -> voice.mp3 + scene_times.json via ElevenLabs
                                          (needs ELEVENLABS_API_KEY in .env)
  python cartoon.py render  <folder> [--preview 40] [--music song.mp3]
                                       -> video.mp4 (missing images become yellow placeholders)
"""
import argparse
import asyncio
import math
import base64
import json
import os
import re
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

import imageio_ffmpeg
import requests
import yaml
from PIL import Image, ImageDraw, ImageFont

import motion
import toon

ROOT = Path(__file__).parent
FF = imageio_ffmpeg.get_ffmpeg_exe()
W, H, FPS = 1920, 1080, 30
YELLOW = (251, 201, 61)
CAPTION_FONT = ROOT / "assets" / "fonts" / "PatrickHandSC-Regular.ttf"

STYLE = (
    "Flat 2D cartoon illustration in a simple, funny explainer-video style. Thick clean black outlines, "
    "flat bright colors, no gradients, no realistic shading. Characters are simple cartoon people with plain "
    "white round heads, small black dot eyes with tiny white highlights, very expressive eyebrows and mouths, "
    "one small hair curl on top of the head, simple bodies and simple clothes. Background is a solid warm "
    "yellow (#FBC93D) unless the scene describes a place; places are drawn simply with the same thick outlines "
    "and flat colors. No text or letters in the image unless the scene gives exact words to write. "
    "16:9 landscape, 1920x1080."
)

# load .env (same as collect.py)
_env = ROOT / ".env"
if _env.exists():
    for _line in _env.read_text(encoding="utf-8").splitlines():
        if "=" in _line and not _line.lstrip().startswith("#"):
            _k, _v = _line.split("=", 1)
            os.environ.setdefault(_k.strip(), _v.strip().strip('"'))


def load(folder):
    spec = yaml.safe_load((folder / "scenes.yaml").read_text(encoding="utf-8"))
    return spec, spec["scenes"]


def image_index(scenes, i):
    """1-based scene number whose image scene i (1-based) uses."""
    img = scenes[i - 1]["img"]
    return int(img[1:]) if img.startswith("@") else i


# ---------------------------------------------------------------- prompts
def cmd_prompts(folder):
    spec, scenes = load(folder)
    out = [f"# Image prompts: {spec.get('title', folder.name)}", "",
           f"Make **{sum(not s['img'].startswith('@') for s in scenes)} images**, 16:9 (1920x1080).",
           f"Save each one in `{folder / 'images'}` with the file name shown (001.png, 002.png, ...).",
           "PNG, JPG or WEBP all work. Scenes marked *reuse* need no new image.", "",
           "Tip: generate image 001 first, then give it to the tool as a style reference for the rest so the",
           "characters stay the same.", "", "## Style (already included in every prompt below)", "", STYLE, ""]
    for i, s in enumerate(scenes, 1):
        if s["img"].startswith("@"):
            out += [f"### {i:03d}: reuse image {int(s['img'][1:]):03d}", ""]
            continue
        out += [f"### {i:03d}.png", f"_Narration: {s['say']}_", "", "```", f"{s['img']}. {STYLE}", "```", ""]
    (folder / "prompts.md").write_text("\n".join(out), encoding="utf-8")
    (folder / "images").mkdir(exist_ok=True)
    print(f"saved {folder / 'prompts.md'}")


# ---------------------------------------------------------------- voice
def eleven_voice_id(key, name):
    if re.fullmatch(r"[A-Za-z0-9]{20}", name):
        return name
    r = requests.get("https://api.elevenlabs.io/v1/voices", headers={"xi-api-key": key}, timeout=30)
    r.raise_for_status()
    voices = r.json()["voices"]
    for v in voices:
        if v["name"].lower().startswith(name.lower()):
            return v["voice_id"]
    raise SystemExit(f"voice '{name}' not found. Available: {', '.join(v['name'] for v in voices)}")


def duration(path):
    err = subprocess.run([FF, "-i", str(path)], capture_output=True, text=True).stderr
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", err)
    return int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])


def cmd_voice_edge(folder, voice_name, rate):
    """One Edge TTS request per scene (long requests get cut off), silence trimmed, then joined."""
    import edge_tts
    spec, scenes = load(folder)
    texts = [sc["say"].strip() for sc in scenes]
    tmp = Path(tempfile.mkdtemp())
    sem = asyncio.Semaphore(6)

    async def one(i, text):
        async with sem:
            for attempt in range(4):
                try:
                    await edge_tts.Communicate(text, voice_name, rate=rate).save(str(tmp / f"{i:03d}.mp3"))
                    return
                except Exception:
                    await asyncio.sleep(2 + attempt * 3)
            raise SystemExit(f"edge-tts failed on scene {i + 1}")

    async def all_():
        await asyncio.gather(*(one(i, t) for i, t in enumerate(texts)))
    asyncio.run(all_())
    trim = ("silenceremove=start_periods=1:start_threshold=-45dB,areverse,"
            "silenceremove=start_periods=1:start_threshold=-45dB,areverse,apad=pad_dur=0.12")
    starts, t, wavs = [], 0.0, []
    for i in range(len(texts)):
        wav = tmp / f"{i:03d}.wav"
        subprocess.run([FF, "-y", "-loglevel", "error", "-i", str(tmp / f"{i:03d}.mp3"), "-af", trim,
                        "-ar", "44100", "-ac", "1", str(wav)], check=True)
        starts.append(t)
        t += duration(wav)
        wavs.append(wav)
    lst = tmp / "list.txt"
    lst.write_text("".join(f"file '{w.as_posix()}'\n" for w in wavs), encoding="utf-8")
    out = folder / "voice.mp3"
    subprocess.run([FF, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                    "-c:a", "libmp3lame", "-b:a", "192k", str(out)], check=True)
    (folder / "scene_times.json").write_text(json.dumps({"starts": starts, "duration": duration(out)}, indent=1))
    print(f"saved {out} ({duration(out) / 60:.1f} min) + scene_times.json")


def cmd_voice(folder, voice_name, speed):
    key = os.environ.get("ELEVENLABS_API_KEY")
    if not key:
        raise SystemExit("ELEVENLABS_API_KEY missing: add it to .env")
    spec, scenes = load(folder)
    vid = eleven_voice_id(key, voice_name)
    texts = [s["say"].strip() for s in scenes]
    # group scenes into requests of <= ~2200 characters
    groups, cur = [], []
    for i, t in enumerate(texts):
        if cur and sum(len(texts[j]) + 1 for j in cur) + len(t) > 2200:
            groups.append(cur)
            cur = []
        cur.append(i)
    groups.append(cur)

    starts, offset, parts = [0.0] * len(texts), 0.0, []
    tmp = Path(tempfile.mkdtemp())
    for gi, g in enumerate(groups):
        text = " ".join(texts[j] for j in g)
        body = {
            "text": text, "model_id": "eleven_multilingual_v2",
            "voice_settings": {"stability": 0.4, "similarity_boost": 0.8, "style": 0.35,
                               "use_speaker_boost": True, "speed": speed},
            "previous_text": " ".join(texts[j] for j in groups[gi - 1]) if gi else None,
            "next_text": " ".join(texts[j] for j in groups[gi + 1]) if gi + 1 < len(groups) else None,
        }
        r = requests.post(f"https://api.elevenlabs.io/v1/text-to-speech/{vid}/with-timestamps"
                          "?output_format=mp3_44100_128",
                          headers={"xi-api-key": key}, json=body, timeout=300)
        if r.status_code != 200:
            raise SystemExit(f"ElevenLabs error {r.status_code}: {r.text[:300]}")
        data = r.json()
        part = tmp / f"part{gi:02d}.mp3"
        part.write_bytes(base64.b64decode(data["audio_base64"]))
        st = data["alignment"]["character_start_times_seconds"]
        pos = 0
        for j in g:
            starts[j] = offset + (st[pos] if pos < len(st) else st[-1])
            pos += len(texts[j]) + 1
        parts.append(part)
        offset += duration(part)
        print(f"  part {gi + 1}/{len(groups)} done ({offset:.0f}s)")
    lst = tmp / "list.txt"
    lst.write_text("".join(f"file '{p.as_posix()}'\n" for p in parts), encoding="utf-8")
    out = folder / "voice.mp3"
    subprocess.run([FF, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                    "-c:a", "libmp3lame", "-b:a", "192k", str(out)], check=True)
    starts[0] = 0.0
    (folder / "scene_times.json").write_text(json.dumps({"starts": starts, "duration": duration(out)}, indent=1))
    print(f"saved {out} ({duration(out) / 60:.1f} min) + scene_times.json")


# ---------------------------------------------------------------- render
def find_image(folder, n):
    for ext in ("png", "jpg", "jpeg", "webp"):
        p = folder / "images" / f"{n:03d}.{ext}"
        if p.exists():
            return p
    return None


def placeholder(n, prompt):
    img = Image.new("RGB", (W, H), YELLOW)
    d = ImageDraw.Draw(img)
    f1, f2 = ImageFont.truetype(str(CAPTION_FONT), 120), ImageFont.truetype(str(CAPTION_FONT), 44)
    d.text((W / 2, 330), f"IMAGE {n:03d}", font=f1, fill=(0, 0, 0), anchor="mm")
    for k, line in enumerate(textwrap.wrap(prompt, 70)[:6]):
        d.text((W / 2, 480 + k * 60), line, font=f2, fill=(60, 50, 20), anchor="mm")
    return img


MOVES = ["in", "right", "out", "left", "in", "up"]


def load_draw(folder):
    p = folder / "draw.txt"
    if not p.exists():
        return None
    lines = [l.strip() for l in p.read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")]
    out = []
    for l in lines:
        out.append(l if l.startswith("@") else [e.strip() for e in l.split(";") if e.strip()])
    return [out[int(x[1:]) - 1] if isinstance(x, str) else x for x in out]


def build_drawn(specs):
    els = []
    for k, sp in enumerate(specs):
        im, pos, is_char = toon.render_element(sp)
        if im is None:
            continue
        blink = toon.render_element(sp, blink=True)[0] if is_char else None
        els.append({"im": im, "blink": blink, "pos": pos, "char": is_char, "k": k})
    return els


def compose_drawn(els, t, s0):
    frame = Image.new("RGB", (W, H), YELLOW)
    for e in els:
        appear = s0 + 0.09 * e["k"]
        if t < appear:
            continue
        a = min(1.0, (t - appear) / 0.28)
        im = e["im"]
        x, y = e["pos"]
        if e["char"]:
            y += 5 * math.sin(2 * math.pi * (t * 0.9 + e["k"] * 0.3))
            if e["blink"] is not None and (t * 0.35 + e["k"] * 0.37) % 1 < 0.045:
                im = e["blink"]
        if a < 1:
            sc = 0.55 + 0.45 * a + 0.16 * math.sin(math.pi * a)
            nw, nh = max(1, int(im.width * sc)), max(1, int(im.height * sc))
            im2 = im.resize((nw, nh), Image.BILINEAR)
            frame.paste(im2, (int(x + (im.width - nw) / 2), int(y + im.height - nh)), im2)
        else:
            frame.paste(im, (int(x), int(y)), im)
    return frame


def cover(img, scale):
    tw, th = int(W * scale), int(H * scale)
    r = max(tw / img.width, th / img.height)
    img = img.resize((int(img.width * r + 0.5), int(img.height * r + 0.5)), Image.LANCZOS)
    x, y = (img.width - tw) // 2, (img.height - th) // 2
    return img.crop((x, y, x + tw, y + th))


def ease_io(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def caption_img(text):
    f = ImageFont.truetype(str(CAPTION_FONT), 96)
    while f.getlength(text) > W * 0.86:
        f = ImageFont.truetype(str(CAPTION_FONT), f.size - 6)
    bb = f.getbbox(text, stroke_width=8)
    im = Image.new("RGBA", (bb[2] - bb[0] + 20, bb[3] - bb[1] + 20), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((10 - bb[0], 10 - bb[1]), text, font=f, fill=(20, 20, 20),
                            stroke_width=8, stroke_fill=(255, 255, 255))
    return im


def image_frame(big, t, s0, p, move):
    bw, bh = big.size
    if move == "in":
        z = 1.12 - 0.10 * p
    elif move == "out":
        z = 1.02 + 0.10 * p
    else:
        z = 1.06
    z -= 0.03 * (1 - ease_io((t - s0) / 0.18))  # quick "pop" when a scene starts
    z = min(z, 1.119)
    cw, ch = W * z, H * z
    cx, cy = bw / 2, bh / 2
    span_x, span_y = (bw - cw) / 2, (bh - ch) / 2
    if move == "right":
        cx += span_x * (2 * p - 1)
    elif move == "left":
        cx -= span_x * (2 * p - 1)
    elif move == "up":
        cy -= span_y * (2 * p - 1)
    cx = min(max(cx, cw / 2), bw - cw / 2)
    cy = min(max(cy, ch / 2), bh - ch / 2)
    return big.resize((W, H), Image.BILINEAR, box=(cx - cw / 2, cy - ch / 2, cx + cw / 2, cy + ch / 2))


def cmd_render(folder, preview, music):
    spec, scenes = load(folder)
    times = json.loads((folder / "scene_times.json").read_text())
    starts, total = times["starts"], times["duration"] + 0.8
    voice = folder / "voice.mp3"
    limit = preview or total
    out = folder / ("preview.mp4" if preview else "video.mp4")
    inputs = ["-i", str(voice)]
    af = "[1:a]apad=pad_dur=1[a]"
    if music:
        inputs += ["-stream_loop", "-1", "-i", music]
        af = "[1:a]apad=pad_dur=1[v];[2:a]volume=0.07[m];[v][m]amix=inputs=2:duration=first:normalize=0[a]"
    cmd = [FF, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
           "-r", str(FPS), "-i", "-", *inputs, "-filter_complex", af, "-map", "0:v", "-map", "[a]",
           "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-t", f"{limit:.2f}", "-movflags", "+faststart", str(out)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    drawn = load_draw(folder)
    missing, cur, big, cap, cache, els = set(), -1, None, None, {}, None
    for f in range(int(limit * FPS)):
        t = f / FPS
        i = max(k for k in range(len(scenes)) if starts[k] <= t)  # 0-based current scene
        if i != cur:
            cur = i
            n = image_index(scenes, i + 1)
            p_img = find_image(folder, n)
            els = None
            if p_img is None and drawn:
                els = build_drawn(drawn[i])
            elif n not in cache:
                p = p_img
                if p is None:
                    missing.add(n)
                src = Image.open(p).convert("RGB") if p else placeholder(n, scenes[n - 1]["img"])
                cache = {n: cover(src, 1.12)}  # keep only the current image in memory
            big = cache.get(n) if els is None else None
            cap = caption_img(scenes[i]["cap"]) if scenes[i].get("cap") else None
            s0 = starts[i]
            s1 = starts[i + 1] if i + 1 < len(starts) else total
            move = MOVES[i % len(MOVES)]
        p = ease_io((t - s0) / max(0.5, s1 - s0))
        if els is not None:
            fr = compose_drawn(els, t, s0)
            z = 1.1 + 0.035 * p
            cw, ch = W / z, H / z
            frame = fr.resize((W, H), Image.BILINEAR, box=((W - cw) / 2, 0.55 * H - 0.55 * ch, (W + cw) / 2, 0.55 * H + 0.45 * ch))
        else:
            frame = image_frame(big, t, s0, p, move)
        if cap is not None:
            a = ease_io((t - s0 - 0.05) / 0.2)
            if a > 0:
                sc = 0.6 + 0.4 * a + 0.08 * (1 - abs(2 * a - 1)) * (a < 1)
                im = cap.resize((max(1, int(cap.width * sc)), max(1, int(cap.height * sc))), Image.BILINEAR)
                frame.paste(im, ((W - im.width) // 2, 70 + (cap.height - im.height) // 2), im)
        proc.stdin.write(frame.tobytes())
        if f % (FPS * 30) == 0:
            print(f"  {t:5.0f}s / {limit:.0f}s", flush=True)
    proc.stdin.close()
    proc.wait()
    print(f"saved {out}")
    if missing:
        print(f"placeholders used for {len(missing)} missing images: {', '.join(f'{n:03d}' for n in sorted(missing))}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["prompts", "voice", "render"])
    ap.add_argument("folder")
    ap.add_argument("--engine", default="edge", choices=["edge", "eleven"])
    ap.add_argument("--voice", help="voice name (edge default en-US-AndrewMultilingualNeural, eleven default Brian)")
    ap.add_argument("--rate", default="+12%", help="edge speaking rate")
    ap.add_argument("--speed", type=float, default=1.05)
    ap.add_argument("--preview", type=float, default=0)
    ap.add_argument("--music")
    a = ap.parse_args()
    folder = Path(a.folder)
    if a.cmd == "prompts":
        cmd_prompts(folder)
    elif a.cmd == "voice":
        if a.engine == "edge":
            _, scenes = load(folder)
            total = motion.voice_edge(folder, [sc["say"].strip() for sc in scenes],
                                      a.voice or "en-US-AndrewMultilingualNeural", a.rate, FF, duration)
            print(f"saved {folder / 'voice.mp3'} ({total / 60:.1f} min) + timing.json")
        else:
            cmd_voice(folder, a.voice or "Brian", a.speed)
    elif (folder / "draw.txt").exists():
        _, scenes = load(folder)
        out = motion.render(folder, scenes, load_draw(folder), FF, a.preview or None)
        print(f"saved {out}")
    else:
        cmd_render(folder, a.preview, a.music)


if __name__ == "__main__":
    main()
