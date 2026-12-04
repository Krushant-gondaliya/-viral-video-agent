"""Find the top-performing channels in a niche (by recent views) using YouTube search.

Usage: python discover.py            (needs env var YOUTUBE_API_KEY)
Output: data/discovery.json + a ranked table printed to the console.
Quota: each search query costs 100 of the free 10,000 daily units.
"""
import json
import os
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

from collect import ROOT, parse_duration, yt_get


def chunks(lst, n):
    for i in range(0, len(lst), n):
        yield lst[i:i + n]


def main():
    key = os.environ["YOUTUBE_API_KEY"]
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8")).get("discovery", {})
    days = cfg.get("days", 30)
    after = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")

    video_ids = set()
    for q in cfg["queries"]:
        res = yt_get("search", key, part="id", q=q, type="video", order="viewCount",
                     publishedAfter=after, regionCode=cfg.get("region", "IN"),
                     relevanceLanguage=cfg.get("language", "hi"), maxResults=50)
        video_ids.update(i["id"]["videoId"] for i in res.get("items", []))
        print(f"[search] {q}: {len(res.get('items', []))}")

    videos = []
    for batch in chunks(sorted(video_ids), 50):
        for v in yt_get("videos", key, part="snippet,statistics,contentDetails", id=",".join(batch))["items"]:
            secs = parse_duration(v["contentDetails"].get("duration"))
            videos.append({
                "id": v["id"], "title": v["snippet"]["title"],
                "channel_id": v["snippet"]["channelId"], "channel": v["snippet"]["channelTitle"],
                "views": int(v["statistics"].get("viewCount", 0)),
                "duration_sec": secs, "is_short": secs <= 180,
                "published": v["snippet"]["publishedAt"],
            })

    by_ch = defaultdict(list)
    for v in videos:
        by_ch[v["channel_id"]].append(v)

    channels = []
    for batch in chunks(list(by_ch), 50):
        for c in yt_get("channels", key, part="snippet,statistics", id=",".join(batch))["items"]:
            # regionCode filters the audience, not the creator: keep only channels from the target country
            if cfg.get("only_country_channels", True) and c["snippet"].get("country") != cfg.get("region", "IN"):
                continue
            vids = sorted(by_ch[c["id"]], key=lambda x: x["views"], reverse=True)
            st = c["statistics"]
            channels.append({
                "channel_id": c["id"],
                "channel": c["snippet"]["title"],
                "handle": c["snippet"].get("customUrl", ""),
                "country": c["snippet"].get("country"),
                "subscribers": int(st.get("subscriberCount", 0)),
                "total_videos": int(st.get("videoCount", 0)),
                "hits": len(vids),
                "hit_views": sum(v["views"] for v in vids),
                "shorts_share": round(sum(v["is_short"] for v in vids) / len(vids), 2),
                "top_videos": [{k: v[k] for k in ("title", "views", "duration_sec", "id")} for v in vids[:3]],
            })
    channels.sort(key=lambda c: c["hit_views"], reverse=True)

    out = ROOT / "data" / "discovery.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps({"generated": datetime.now(timezone.utc).isoformat(), "days": days,
                               "queries": cfg["queries"], "channels": channels}, ensure_ascii=False, indent=2),
                   encoding="utf-8")
    print(f"\n{'#':>2} {'views(' + str(days) + 'd hits)':>16} {'subs':>10} {'hits':>4} {'shorts':>6}  channel")
    for i, c in enumerate(channels[:30], 1):
        print(f"{i:>2} {c['hit_views']:>16,} {c['subscribers']:>10,} {c['hits']:>4} {c['shorts_share']:>6}  "
              f"{c['channel']} {c['handle']}")
    print(f"\nsaved {out}")


if __name__ == "__main__":
    main()
