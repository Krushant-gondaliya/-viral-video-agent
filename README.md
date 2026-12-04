# Viral Video Agent

Roj savare competitors na YouTube + Instagram videos jove, kya video viral thaya ane kem
thaya te shodhe, ane tamara mate navo video taiyar kare: report, script, titles, thumbnail
text ane AI voiceover (MP3).

## Files
| File | Kaam |
|---|---|
| `config.yaml` | Competitors, niche, language, voice — **aa bharo** |
| `collect.py` | YouTube API + Instagram thi data lave → `data/<date>/raw.json` |
| `voice.py` | Script nu free AI voiceover (Edge TTS) → `voiceover.mp3` |
| `DAILY_TASK.md` | Cloud agent roj shu kare te instructions |

## Roj nu output: `data/<date>/`
- `report.md`: viral outliers, kem viral thaya, patterns, 3 video ideas
- `script.md`: #1 idea no full script, titles, thumbnail text, scenes, hashtags
- `voiceover.mp3` + `voiceover.srt`: taiyar voice ane subtitles

## Local test
```
pip install -r requirements.txt
$env:YOUTUBE_API_KEY = "your-key"
python collect.py
```

## YouTube API key (free)
1. https://console.cloud.google.com → new project
2. "APIs & Services" → Library → **YouTube Data API v3** → Enable
3. Credentials → Create credentials → API key
