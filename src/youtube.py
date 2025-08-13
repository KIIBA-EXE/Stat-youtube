from __future__ import annotations
import os
from typing import Dict, Iterable, List, Optional

from googleapiclient.discovery import build


def _client(api_key: str):
    return build("youtube", "v3", developerKey=api_key)


def _get_channel_id_from_handle(api_key: str, handle: str) -> Optional[str]:
    """Resolve a @handle to a channelId using the YouTube Data API search endpoint."""
    yt = _client(api_key)
    res = yt.search().list(part="snippet", q=handle, type="channel", maxResults=1).execute()
    items = res.get("items", [])
    if not items:
        return None
    item = items[0]
    # Préfère id.channelId; fallback sur snippet.channelId si besoin
    return item.get("id", {}).get("channelId") or item.get("snippet", {}).get("channelId")


def _get_uploads_playlist_id(yt, channel_id: str) -> str:
    channels = yt.channels().list(part="contentDetails", id=channel_id).execute()
    items = channels.get("items", [])
    if not items:
        raise RuntimeError("Channel not found or inaccessible")
    return items[0]["contentDetails"]["relatedPlaylists"]["uploads"]


def _list_video_ids(yt, uploads_playlist: str, max_results: int) -> List[str]:
    video_ids: List[str] = []
    next_page_token = None
    while True:
        pl = yt.playlistItems().list(
            part="contentDetails",
            playlistId=uploads_playlist,
            maxResults=min(max_results, 50),
            pageToken=next_page_token,
        ).execute()
        for it in pl.get("items", []):
            vid = it["contentDetails"]["videoId"]
            video_ids.append(vid)
            if len(video_ids) >= max_results:
                break
        next_page_token = pl.get("nextPageToken")
        if not next_page_token or len(video_ids) >= max_results:
            break
    return video_ids


def _iter_playlist_video_ids(yt, uploads_playlist: str):
    next_page_token = None
    while True:
        pl = yt.playlistItems().list(
            part="contentDetails",
            playlistId=uploads_playlist,
            maxResults=50,
            pageToken=next_page_token,
        ).execute()
        for it in pl.get("items", []):
            yield it["contentDetails"]["videoId"]
        next_page_token = pl.get("nextPageToken")
        if not next_page_token:
            break


def _parse_iso8601_duration(duration: str) -> int:
    """Parse ISO8601 duration like 'PT1H2M3S' to seconds (int)."""
    if not duration or not duration.startswith("P"):
        return 0
    # Expect only time component (PT...)
    hours = minutes = seconds = 0
    num = ""
    in_time = False
    for ch in duration:
        if ch == "T":
            in_time = True
            continue
        if ch.isdigit():
            num += ch
            continue
        if not in_time:
            # Ignore date components (Y,M,D) if ever present
            num = ""
            continue
        if ch == "H" and num:
            hours = int(num); num = ""
        elif ch == "M" and num:
            minutes = int(num); num = ""
        elif ch == "S" and num:
            seconds = int(num); num = ""
    return hours * 3600 + minutes * 60 + seconds


def _fetch_video_details(yt, ids: List[str], min_duration_seconds: Optional[int] = None, max_duration_seconds: Optional[int] = None) -> List[Dict]:
    videos: List[Dict] = []
    for i in range(0, len(ids), 50):
        batch = ",".join(ids[i : i + 50])
        vres = yt.videos().list(part="snippet,statistics,contentDetails", id=batch).execute()
        for v in vres.get("items", []):
            sn = v.get("snippet", {})
            st = v.get("statistics", {})
            cd = v.get("contentDetails", {})
            dur = _parse_iso8601_duration(cd.get("duration", ""))
            # Filters: keep only videos within [min, max) seconds
            if min_duration_seconds is not None and dur < min_duration_seconds:
                continue
            if max_duration_seconds is not None and dur >= max_duration_seconds:
                continue
            vid = v["id"]
            videos.append(
                {
                    "id": vid,
                    "title": sn.get("title"),
                    "url": f"https://www.youtube.com/watch?v={vid}",
                    "publishedAt": sn.get("publishedAt"),
                    "viewCount": int(st.get("viewCount", 0)),
                    "likeCount": int(st.get("likeCount", 0)),
                    "commentCount": int(st.get("commentCount", 0)),
                    "durationSeconds": dur,
                }
            )
    return videos


def get_videos(api_key: str, channel_id: Optional[str] = None, handle: Optional[str] = None, max_results: int = 50, min_duration_seconds: Optional[int] = None, max_duration_seconds: Optional[int] = None) -> List[Dict]:
    """Return list of videos with stats for a channel.

    Each item contains: id, title, url, publishedAt, viewCount, likeCount, commentCount
    """
    if not channel_id and handle:
        channel_id = _get_channel_id_from_handle(api_key, handle)
    if not channel_id:
        raise ValueError("Missing channel_id or handle could not be resolved")

    yt = _client(api_key)
    uploads_playlist = _get_uploads_playlist_id(yt, channel_id)

    results: List[Dict] = []
    batch: List[str] = []
    for vid in _iter_playlist_video_ids(yt, uploads_playlist):
        batch.append(vid)
        if len(batch) == 50:
            results.extend(_fetch_video_details(yt, batch, min_duration_seconds=min_duration_seconds, max_duration_seconds=max_duration_seconds))
            if len(results) >= max_results:
                break
            batch = []
    if batch and len(results) < max_results:
        results.extend(_fetch_video_details(yt, batch, min_duration_seconds=min_duration_seconds, max_duration_seconds=max_duration_seconds))

    return results[:max_results]
