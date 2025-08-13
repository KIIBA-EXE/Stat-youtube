from __future__ import annotations
import os
import sys
import argparse
from dotenv import load_dotenv

from .youtube import get_videos
from .notion_client import NotionVideos


def main(argv=None):
    parser = argparse.ArgumentParser(description="Sync YouTube videos to Notion database")
    parser.add_argument("--max", dest="max_results", type=int, default=None, help="Max videos to fetch")
    parser.add_argument("-q", "--quiet", action="store_true")
    args = parser.parse_args(argv)

    # Ensure new .env values override any previously exported env vars
    load_dotenv(override=True)

    notion_token = os.getenv("NOTION_TOKEN")
    notion_db = os.getenv("NOTION_DATABASE_ID")
    yt_key = os.getenv("YOUTUBE_API_KEY")
    channel_id = os.getenv("YOUTUBE_CHANNEL_ID")
    handle = os.getenv("YOUTUBE_HANDLE")
    default_max = int(os.getenv("MAX_RESULTS", "50"))
    max_results = args.max_results or default_max

    if not all([notion_token, (notion_db or os.getenv("NOTION_DATABASE_IDS")), yt_key]) or not (channel_id or handle):
        print("Configuration manquante. Voir README.md et .env.example", file=sys.stderr)
        sys.exit(1)

    # Optional: custom property names to match user's DB columns
    prop_names = {
        key: os.getenv(env) or None
        for key, env in [
            ("title", "NOTION_PROP_TITLE"),
            ("url", "NOTION_PROP_URL"),
            ("views", "NOTION_PROP_VIEWS"),
            ("likes", "NOTION_PROP_LIKES"),
            ("comments", "NOTION_PROP_COMMENTS"),
            ("published", "NOTION_PROP_PUBLISHED"),
            ("id", "NOTION_PROP_ID"),
            ("duration", "NOTION_PROP_DURATION"),
        ]
    }
    # Remove None values
    prop_names = {k: v for k, v in prop_names.items() if v}

    # Global defaults
    min_minutes = int(os.getenv("MIN_DURATION_MINUTES", "3"))
    shorts_max_seconds = int(os.getenv("SHORT_MAX_SECONDS", "180"))

    # Multiple databases support (comma separated). Optional per-DB flags using syntax id|short or id|long
    db_ids_env = os.getenv("NOTION_DATABASE_IDS", "")
    raw_items = [s.strip() for s in db_ids_env.split(",") if s.strip()] or [notion_db]

    # Prepare tasks: for each DB decide filters
    db_tasks = []
    for item in raw_items:
        # Allow pattern: <dbid>|short  OR  <dbid>|long
        parts = item.split("|")
        dbid = parts[0]
        mode = parts[1].lower() if len(parts) > 1 else None
        if mode == "short":
            db_tasks.append({
                "dbid": dbid,
                "min_seconds": None,
                "max_seconds": shorts_max_seconds,
                "label": "SHORTS",
            })
        elif mode == "long":
            db_tasks.append({
                "dbid": dbid,
                "min_seconds": min_minutes * 60,
                "max_seconds": None,
                "label": "LONG",
            })
        else:
            # Default: obey global min filter
            db_tasks.append({
                "dbid": dbid,
                "min_seconds": min_minutes * 60,
                "max_seconds": None,
                "label": "DEFAULT",
            })

    total_created = total_updated = total_archived_short = total_archived = total_archived_long = 0

    for task in db_tasks:
        db_id = task["dbid"]

        # Fetch enough videos matching the filter for this DB
        videos = get_videos(
            yt_key,
            channel_id=channel_id,
            handle=handle,
            max_results=max_results,
            min_duration_seconds=task["min_seconds"],
            max_duration_seconds=task["max_seconds"],
        )

        notion = NotionVideos(notion_token, db_id, property_names=prop_names)
        count_created = 0
        count_updated = 0
        for v in videos:
            page_id_before = notion.find_page_by_video_id(v["id"])
            page_id_after = notion.upsert_video(v)
            if page_id_before:
                count_updated += 1
            else:
                count_created += 1
            if not args.quiet:
                print(f"[{db_id[:8]}|{task['label']}] Synced: {v['title']} -> {page_id_after}")

        # Prune by duration based on DB mode
        archived_short = archived_long = 0
        if "duration" in prop_names:
            if task["min_seconds"]:
                # Archive rows with duration < min
                archived_short = notion.prune_by_duration(min_seconds=task["min_seconds"])
            if task["max_seconds"]:
                # Archive rows with duration > max
                archived_long = notion.prune_by_duration_max(max_seconds=task["max_seconds"])

        # Prune to keep only the most recent N entries in the DB
        archived = notion.prune(keep=max_results)

        total_created += count_created
        total_updated += count_updated
        total_archived_short += archived_short
        total_archived_long += archived_long
        total_archived += archived

        if not args.quiet:
            print(
                f"[{db_id[:8]}|{task['label']}] DB done. Créés: {count_created}, Mis à jour: {count_updated}, "
                f"Archivés (<min): {archived_short}, Archivés (>max): {archived_long}, Archivés (taille): {archived}"
            )

    if not args.quiet:
        print(
            f"Terminé (toutes DB). Créés: {total_created}, Mis à jour: {total_updated}, "
            f"Archivés (<min): {total_archived_short}, Archivés (>max): {total_archived_long}, Archivés (taille): {total_archived}"
        )


if __name__ == "__main__":
    main()
