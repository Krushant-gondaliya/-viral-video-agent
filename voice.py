"""Turn the voiceover text of a script into an MP3 using free Edge TTS.

Usage: python voice.py data/<date>/voiceover.txt
Output: same folder, voiceover.mp3 (+ voiceover.srt subtitles)
"""
import asyncio
import sys
from pathlib import Path

import edge_tts
import yaml

ROOT = Path(__file__).parent


async def run(txt_path: Path):
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8")).get("voice", {})
    text = txt_path.read_text(encoding="utf-8").strip()
    if not text:
        raise SystemExit("voiceover text is empty")
    comm = edge_tts.Communicate(text, cfg.get("name", "hi-IN-MadhurNeural"), rate=cfg.get("rate", "+0%"))
    subs = edge_tts.SubMaker()
    mp3 = txt_path.with_suffix(".mp3")
    with open(mp3, "wb") as f:
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] in ("WordBoundary", "SentenceBoundary"):
                subs.feed(chunk)
    try:
        txt_path.with_suffix(".srt").write_text(subs.get_srt(), encoding="utf-8")
    except Exception:
        pass  # subtitles are optional (older edge-tts versions differ)
    print(f"saved {mp3}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python voice.py <voiceover.txt>")
    asyncio.run(run(Path(sys.argv[1])))
