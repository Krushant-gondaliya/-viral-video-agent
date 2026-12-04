"""Collect competitor data from YouTube and Instagram.

Usage:  python collect.py            (needs env var YOUTUBE_API_KEY)
Output: data/<YYYY-MM-DD>/raw.json
"""
import json
import os
import re
import statistics
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
import yaml

ROOT = Path(__file__).parent
API = "https://www.googleapis.com/youtube/v3"

# Load KEY=value lines from .env (gitignored) so the API key need not be set in every shell.
_env = ROOT / ".env"
if _env.exists():
    for _line in _env.read_text(encoding="utf-8").splitlines():
        if "=" in _line and not _line.lstrip().startswith("#"):
            _k, _v = _line.split("=", 1)
            os.environ.setdefault(_k.strip(), _v.strip().strip('"'))


def load_config():
    with open(ROOT / "config.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def yt_get(endpoint, key, **params):
    params["key"] = key
    r = requests.get(f"{API}/{endpoint}", params=params, timeout=30)
    if r.status_code != 200:
        raise RuntimeError(f"YouTube API {endpoint} failed: {r.status_code} {r.text[:300]}")
    return r.json()


def parse_duration(iso):
    """PT1M5S -> 65 seconds."""
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    if not m:
        return 0
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s


def resolve_channel(ref, key):
    ref = ref.strip()
    if ref.startswith("UC"):
        params = {"id": ref}
    else:
        params = {"forHandle": ref if ref.startswith("@") else "@" + ref}
    data = yt_get("channels", key, part="snippet,statistics,contentDetails", **params)
    if not data.get("items"):
        raise RuntimeError(f"channel not found: {ref}")
    return data["items"][0]


def youtube_channel(ref, key, lookback_days):
    ch = resolve_channel(ref, key)
    uploads = ch["contentDetails"]["relatedPlaylists"]["uploads"]
    items = yt_get("playlistItems", key, part="contentDetails", playlistId=uploads, maxResults=50)["items"]
    ids = [i["contentDetails"]["videoId"] for i in items]
    videos = []
    if ids:
        vids = yt_get("videos", key, part="snippet,statistics,contentDetails", id=",".join(ids))["items"]
        now = datetime.now(timezone.utc)
        for v in vids:
            published = datetime.fromisoformat(v["snippet"]["publishedAt"].replace("Z", "+00:00"))
            hours = max((now - published).total_seconds() / 3600, 1)
            st = v.get("statistics", {})
            views = int(st.get("viewCount", 0))
            secs = parse_duration(v["contentDetails"].get("duration"))
            videos.append({
                "id": v["id"],
                "url": f"https://www.youtube.com/watch?v={v['id']}",
                "title": v["snippet"]["title"],
                "description": v["snippet"].get("description", "")[:500],
                "tags": v["snippet"].get("tags", [])[:15],
                "published": v["snippet"]["publishedAt"],
                "age_hours": round(hours, 1),
                "duration_sec": secs,
                "is_short": secs <= 180,
                "views": views,
                "likes": int(st.get("likeCount", 0)),
                "comments": int(st.get("commentCount", 0)),
                "views_per_hour": round(views / hours, 1),
                "thumbnail": v["snippet"]["thumbnails"].get("high", {}).get("url"),
            })
    # outlier score = views / median views of this channel's last 50 uploads
    median = statistics.median([v["views"] for v in videos]) if videos else 0
    cutoff = datetime.now(timezone.utc) - timedelta(days=lookback_days)
    for v in videos:
        v["outlier_score"] = round(v["views"] / median, 2) if median else 0
        v["recent"] = datetime.fromisoformat(v["published"].replace("Z", "+00:00")) >= cutoff
    return {
        "platform": "youtube",
        "channel": ch["snippet"]["title"],
        "ref": ref,
        "subscribers": int(ch["statistics"].get("subscriberCount", 0)),
        "median_views": median,
        "videos": sorted(videos, key=lambda x: x["outlier_score"], reverse=True),
    }


def fetch_transcript(video_id):
    try:
        from youtube_transcript_api import YouTubeTranscriptApi
        api = YouTubeTranscriptApi()
        t = api.fetch(video_id, languages=["hi", "en", "gu", "en-US"])
        return " ".join(s.text for s in t)[:6000]
    except Exception as e:  # YouTube often blocks cloud IPs; not fatal
        return f"[transcript unavailable: {type(e).__name__}]"


def instagram_profile(username, lookback_days):
    import instaloader
    L = instaloader.Instaloader(download_pictures=False, download_videos=False,
                                download_video_thumbnails=False, save_metadata=False, quiet=True)
    profile = instaloader.Profile.from_username(L.context, username)
    cutoff = datetime.now(timezone.utc) - timedelta(days=lookback_days * 2)
    posts = []
    for i, p in enumerate(profile.get_posts()):
        if i >= 24:
            break
        date = p.date_utc.replace(tzinfo=timezone.utc)
        if date < cutoff and posts:
            break
        posts.append({
            "url": f"https://www.instagram.com/p/{p.shortcode}/",
            "caption": (p.caption or "")[:600],
            "date": date.isoformat(),
            "is_video": p.is_video,
            "views": p.video_view_count if p.is_video else None,
            "likes": p.likes,
            "comments": p.comments,
        })
    likes = [p["likes"] for p in posts] or [0]
    median = statistics.median(likes)
    for p in posts:
        p["outlier_score"] = round(p["likes"] / median, 2) if median else 0
    return {
        "platform": "instagram",
        "channel": username,
        "followers": profile.followers,
        "median_likes": median,
        "posts": sorted(posts, key=lambda x: x["outlier_score"], reverse=True),
    }


def main():
    cfg = load_config()
    a = cfg.get("analysis", {})
    lookback = a.get("lookback_days", 14)
    key = os.environ.get("YOUTUBE_API_KEY")
    today = datetime.now(timezone(timedelta(hours=5, minutes=30))).strftime("%Y-%m-%d")
    out_dir = ROOT / "data" / today
    out_dir.mkdir(parents=True, exist_ok=True)

    result = {"date": today, "config": cfg.get("channel", {}), "youtube": [], "instagram": [], "errors": []}

    if not key:
        result["errors"].append("YOUTUBE_API_KEY not set - YouTube skipped")
    else:
        for ref in cfg.get("youtube_competitors") or []:
            if "REPLACE" in ref:
                continue
            try:
                result["youtube"].append(youtube_channel(ref, key, lookback))
                print(f"[youtube] ok: {ref}")
            except Exception as e:
                result["errors"].append(f"youtube {ref}: {e}")
                print(f"[youtube] FAIL {ref}: {e}", file=sys.stderr)

        # transcripts for the biggest recent outliers across all channels
        recent = [v for ch in result["youtube"] for v in ch["videos"] if v["recent"]]
        recent.sort(key=lambda v: v["outlier_score"], reverse=True)
        for v in recent[: a.get("top_n_transcripts", 5)]:
            v["transcript"] = fetch_transcript(v["id"])

    for user in cfg.get("instagram_competitors") or []:
        if "REPLACE" in user:
            continue
        try:
            result["instagram"].append(instagram_profile(user, lookback))
            print(f"[instagram] ok: {user}")
        except Exception as e:
            result["errors"].append(f"instagram {user}: {type(e).__name__}: {str(e)[:200]}")
            print(f"[instagram] FAIL {user}: {e}", file=sys.stderr)

    path = out_dir / "raw.json"
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"saved {path}  (youtube channels: {len(result['youtube'])}, "
          f"instagram: {len(result['instagram'])}, errors: {len(result['errors'])})")


if __name__ == "__main__":
    main()
